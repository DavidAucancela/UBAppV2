"""API para el bot de WhatsApp (n8n). Todas las rutas piden la cabecera X-Bot-Token."""
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.archivos.models import Envio, EventoEnvio, Producto
from apps.usuarios.models import Usuario

from .datos import buscar_clientes, buscar_paquetes, cliente_json, paquete_json, solo_digitos
from .models import ConversacionBot, MensajeBot, RegistroBot
from .permisos import TokenBot

CAMPOS_EDITABLES = ['nombre', 'cedula', 'correo', 'telefono', 'ciudad', 'provincia', 'direccion']


class BotView(APIView):
    authentication_classes = []
    permission_classes = [TokenBot]
    throttle_classes = []


def _errores(exc):
    if hasattr(exc, 'message_dict'):
        return {k: [str(m) for m in v] for k, v in exc.message_dict.items()}
    return {'detalle': [str(m) for m in exc.messages]}


# ---------- Clientes ----------

class BuscarClienteView(BotView):
    """GET ?telefono=&correo=&casillero=&cedula= -> clientes que coinciden, con sus paquetes activos."""
    def get(self, request):
        p = request.query_params
        clientes = buscar_clientes(p.get('telefono', ''), p.get('correo', ''), p.get('casillero', ''), p.get('cedula', ''))
        return Response({'encontrados': len(clientes), 'clientes': [cliente_json(u) for u in clientes]})


class ClienteView(BotView):
    """GET datos del cliente. PATCH actualiza nombre, cédula, correo, teléfono, ciudad, provincia o dirección."""
    def get(self, request, pk):
        u = get_object_or_404(Usuario, pk=pk, rol=Usuario.COMPRADOR)
        return Response(cliente_json(u))

    def patch(self, request, pk):
        u = get_object_or_404(Usuario, pk=pk, rol=Usuario.COMPRADOR)
        cambios = {k: str(v).strip() for k, v in request.data.items() if k in CAMPOS_EDITABLES and v not in (None, '')}
        if not cambios:
            return Response({'error': 'No hay datos para actualizar', 'campos_permitidos': CAMPOS_EDITABLES}, status=400)
        if 'telefono' in cambios:
            cambios['telefono'] = solo_digitos(cambios['telefono'])[-15:]
        if 'cedula' in cambios:
            cambios['cedula'] = solo_digitos(cambios['cedula'])
        for k, v in cambios.items():
            setattr(u, k, v)
        try:
            otros = [f.name for f in Usuario._meta.fields if f.name not in cambios]
            u.clean_fields(exclude=otros)
            u.validate_unique(exclude=otros)
        except ValidationError as exc:
            return Response({'error': 'Datos no válidos', 'detalles': _errores(exc)}, status=400)
        u.save(update_fields=list(cambios.keys()) + ['fecha_actualizacion'])
        return Response({'actualizado': list(cambios.keys()), 'cliente': cliente_json(u, con_paquetes=False)})


class ServiciosClienteView(BotView):
    """POST {categoria: 'B'|'C'} -> habilita ese servicio para generar la instrucción de envío."""
    def post(self, request, pk):
        u = get_object_or_404(Usuario, pk=pk, rol=Usuario.COMPRADOR)
        cat = str(request.data.get('categoria', '')).upper()
        if cat not in ('B', 'C'):
            return Response({'error': 'categoria debe ser B o C'}, status=400)
        u.servicios_habilitados = ''.join(sorted(set(u.servicios_habilitados or '') | {cat}))
        u.save(update_fields=['servicios_habilitados', 'fecha_actualizacion'])
        return Response({'servicios_habilitados': u.servicios_habilitados})


# ---------- Paquetes ----------

class BuscarPaqueteView(BotView):
    """GET ?q=<tracking, guía DAIREC… o WH> -> paquetes con su historial."""
    def get(self, request):
        paquetes = buscar_paquetes(request.query_params.get('q', ''))
        return Response({'encontrados': len(paquetes), 'paquetes': [paquete_json(e) for e in paquetes]})


class PaqueteView(BotView):
    def get(self, request, pk):
        return Response(paquete_json(get_object_or_404(Envio, pk=pk)))


class FacturaPaqueteView(BotView):
    """POST {url} -> el cliente mandó la factura por WhatsApp."""
    def post(self, request, pk):
        e = get_object_or_404(Envio, pk=pk)
        url = str(request.data.get('url', ''))[:1000]
        try:
            URLValidator()(url)
        except ValidationError:
            url = ''  # la factura se marca igual; el enlace solo se guarda si es válido
        e.tiene_factura = True
        e.factura_url = url
        e.save(update_fields=['tiene_factura', 'factura_url', 'fecha_actualizacion'])
        EventoEnvio.objects.create(envio=e, etapa=e.etapa, nota='Factura recibida por WhatsApp', origen='bot')
        return Response(paquete_json(e))


class PrealertaView(BotView):
    """POST {cliente_id, tracking, tienda, descripcion, valor_usd} -> registra un paquete que viene en camino a Miami."""
    def post(self, request):
        d = request.data
        u = get_object_or_404(Usuario, pk=d.get('cliente_id'), rol=Usuario.COMPRADOR)
        tracking = str(d.get('tracking', '')).upper().replace(' ', '')
        if len(tracking) < 6:
            return Response({'error': 'tracking no válido'}, status=400)
        existente = Envio.objects.filter(tracking_tienda__iexact=tracking).first()
        if existente:
            return Response({'creado': False, 'paquete': paquete_json(existente)})
        with transaction.atomic():
            n = Envio.all_objects.count() + 10001
            while Envio.all_objects.filter(hawb=f'WH{n}').exists():
                n += 1
            e = Envio(hawb=f'WH{n}', comprador=u, etapa='prealertado', tracking_tienda=tracking,
                      tienda=str(d.get('tienda', ''))[:40], observaciones='Prealertado por WhatsApp')
            e._origen_cambio = 'bot'
            e.save()
            # Producto provisional: el peso real se carga cuando llega a la bodega
            Producto.objects.create(envio=e, descripcion=(str(d.get('descripcion') or 'Paquete prealertado'))[:200],
                                    peso=Decimal('0.01'), cantidad=1, valor=Decimal(str(d.get('valor_usd') or 0)))
            e.actualizar_totales()
        return Response({'creado': True, 'paquete': paquete_json(e)}, status=201)


# ---------- Memoria del bot ----------

class MensajesView(BotView):
    """POST {kommo_id, lead_id, texto, tipo, adjunto} -> guarda el mensaje. Si ya existía: duplicado=true."""
    def post(self, request):
        d = request.data
        kommo_id = str(d.get('kommo_id', '')).strip()
        lead_id = str(d.get('lead_id', '')).strip()
        if not kommo_id or not lead_id:
            return Response({'error': 'kommo_id y lead_id son obligatorios'}, status=400)
        m, creado = MensajeBot.objects.get_or_create(kommo_id=kommo_id, defaults={
            'lead_id': lead_id, 'texto': str(d.get('texto', ''))[:4000], 'tipo': str(d.get('tipo', ''))[:20],
            'adjunto': str(d.get('adjunto', ''))[:1000]})
        return Response({'duplicado': not creado, 'id': m.id})


class TomarMensajesView(BotView):
    """POST {lead_id, kommo_id} -> después de esperar unos segundos, la ejecución del último mensaje
    se queda con todos los pendientes del lead. Las demás reciben tomar=false y terminan."""
    def post(self, request):
        lead_id = str(request.data.get('lead_id', ''))
        kommo_id = str(request.data.get('kommo_id', ''))
        with transaction.atomic():
            pendientes = list(MensajeBot.objects.select_for_update()
                              .filter(lead_id=lead_id, procesado=False).order_by('id'))
            if not pendientes:
                return Response({'tomar': False, 'motivo': 'sin pendientes'})
            if pendientes[-1].kommo_id != kommo_id:
                return Response({'tomar': False, 'motivo': 'llegó un mensaje más nuevo'})
            MensajeBot.objects.filter(id__in=[m.id for m in pendientes]).update(procesado=True)
        return Response({'tomar': True, 'mensajes': [
            {'kommo_id': m.kommo_id, 'texto': m.texto, 'tipo': m.tipo, 'adjunto': m.adjunto,
             'recibido': m.recibido.isoformat()} for m in pendientes]})


class ConversacionView(BotView):
    """GET / PUT {datos, pausa_hasta, cliente_id} / DELETE (reiniciar) la conversación de un lead."""
    def get(self, request, lead_id):
        c = ConversacionBot.objects.filter(lead_id=lead_id).first()
        if not c:
            return Response({'existe': False, 'lead_id': lead_id, 'datos': {}, 'pausa_hasta': None, 'cliente_id': None})
        return Response({'existe': True, 'lead_id': lead_id, 'datos': c.datos, 'cliente_id': c.cliente_id,
                         'pausa_hasta': c.pausa_hasta.isoformat() if c.pausa_hasta else None,
                         'actualizado': c.actualizado.isoformat()})

    def put(self, request, lead_id):
        d = request.data
        c, _ = ConversacionBot.objects.get_or_create(lead_id=lead_id)
        if 'datos' in d:
            c.datos = d.get('datos') or {}
        if 'pausa_hasta' in d:
            c.pausa_hasta = parse_datetime(d['pausa_hasta']) if d.get('pausa_hasta') else None
        if 'cliente_id' in d:
            c.cliente = Usuario.objects.filter(pk=d.get('cliente_id')).first() if d.get('cliente_id') else None
        c.save()
        return Response({'guardado': True})

    def delete(self, request, lead_id):
        ConversacionBot.objects.filter(lead_id=lead_id).delete()
        MensajeBot.objects.filter(lead_id=lead_id, procesado=False).update(procesado=True)
        return Response({'borrado': True})


class RegistrosView(BotView):
    """POST {lead_id, cliente_id, intencion, resultado, resumen} -> una línea para el reporte."""
    def post(self, request):
        d = request.data
        cliente = Usuario.objects.filter(pk=d.get('cliente_id')).first() if d.get('cliente_id') else None
        r = RegistroBot.objects.create(
            lead_id=str(d.get('lead_id', ''))[:30], cliente=cliente,
            intencion=str(d.get('intencion', ''))[:30], resultado=str(d.get('resultado', ''))[:30],
            resumen=str(d.get('resumen', ''))[:2000])
        return Response({'id': r.id}, status=201)


class ReporteView(BotView):
    """GET ?horas=24 -> resumen de lo que hizo el bot y de los paquetes."""
    def get(self, request):
        try:
            horas = max(1, min(int(request.query_params.get('horas', 24)), 24 * 31))
        except ValueError:
            horas = 24
        desde = timezone.now() - timedelta(hours=horas)
        regs = RegistroBot.objects.filter(creado__gte=desde)
        eventos = EventoEnvio.objects.filter(fecha__gte=desde).exclude(origen='demo')
        return Response({
            'desde': desde.isoformat(),
            'horas': horas,
            'conversaciones': regs.values('lead_id').distinct().count(),
            'respuestas': regs.count(),
            'por_intencion': dict(Counter(regs.values_list('intencion', flat=True))),
            'por_resultado': dict(Counter(regs.values_list('resultado', flat=True))),
            'casos_para_asesor': [
                {'lead_id': r.lead_id, 'intencion': r.intencion, 'resumen': r.resumen[:300], 'fecha': r.creado.isoformat()}
                for r in regs.filter(resultado='asesor')[:30]],
            'cambios_de_etapa': eventos.count(),
            'avisos_enviados': eventos.filter(aviso__startswith='enviado').count(),
            'avisos_con_error': eventos.filter(aviso__startswith='error').count(),
            'paquetes_por_etapa': {x['etapa']: x['n'] for x in Envio.objects.values('etapa').annotate(n=Count('id'))},
            'retenidos': [paquete_json(e, historial=False) for e in Envio.objects.filter(etapa='retenido')[:20]],
        })

