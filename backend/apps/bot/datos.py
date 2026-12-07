"""Búsquedas y formato de datos para el bot. Todo lo que el bot ve de UBApp pasa por aquí."""
import re
from decimal import Decimal

from django.db.models import Q

from apps.archivos.models import Envio
from apps.usuarios.models import Usuario

KG_A_LB = Decimal('2.20462')
ETAPAS_FINALES = ('entregado', 'cancelado')
CAMPOS_PERFIL = ['nombre', 'cedula', 'correo', 'telefono', 'ciudad', 'direccion']


def solo_digitos(texto):
    return re.sub(r'\D', '', texto or '')


def normalizar_casillero(texto):
    """'ec 10001', 'EC10001' o 'dec10001' -> 'DEC10001' (la cuenta nueva es la misma con una D adelante)."""
    t = re.sub(r'[\s\-]', '', (texto or '').upper())
    m = re.match(r'^D?EC(\d{3,})$', t)
    return f'DEC{m.group(1)}' if m else t


def buscar_clientes(telefono='', correo='', casillero='', cedula=''):
    """Compradores que coinciden con cualquiera de los datos dados."""
    filtro = Q()
    tel = solo_digitos(telefono)
    if len(tel) >= 9:
        # Ecuador: 0991234567 y +593 99 123 4567 terminan en los mismos 9 dígitos
        filtro |= Q(telefono__endswith=tel[-9:])
    if correo:
        filtro |= Q(correo__iexact=correo.strip())
    if casillero:
        filtro |= Q(casillero__iexact=normalizar_casillero(casillero))
    if cedula and len(solo_digitos(cedula)) == 10:
        filtro |= Q(cedula=solo_digitos(cedula))
    if not filtro:
        return Usuario.objects.none()
    return Usuario.objects.filter(filtro, rol=Usuario.COMPRADOR, is_active=True).distinct()[:3]


def cliente_json(u, con_paquetes=True):
    datos = {
        'id': u.id,
        'nombre': u.nombre,
        'casillero': u.casillero or '',
        'correo': u.correo or '',
        'telefono': u.telefono or '',
        'cedula': u.cedula or '',
        'ciudad': u.ciudad or '',
        'provincia': u.provincia or '',
        'direccion': u.direccion or '',
        'servicios_habilitados': u.servicios_habilitados or '',
        'datos_faltantes': [c for c in CAMPOS_PERFIL if not getattr(u, c, None)],
    }
    if con_paquetes:
        envios = (Envio.objects.filter(comprador=u)
                  .exclude(etapa__in=ETAPAS_FINALES)
                  .prefetch_related('productos', 'eventos')
                  .order_by('-fecha_actualizacion')[:10])
        datos['paquetes_activos'] = [paquete_json(e, historial=False) for e in envios]
    return datos


def paquete_json(e, historial=True):
    productos = list(e.productos.all())
    eventos = list(e.eventos.all()[:8])
    datos = {
        'id': e.id,
        'wh': e.hawb,
        'tracking': e.tracking_tienda,
        'tienda': e.tienda,
        'guia_aerea': e.guia_aerea,
        'descripcion': ', '.join(p.descripcion for p in productos)[:200],
        'peso_lb': float((Decimal(str(e.peso_total or 0)) * KG_A_LB).quantize(Decimal('0.1'))),
        'valor_usd': float(e.valor_total or 0),
        'etapa': e.etapa,
        'etapa_texto': e.etapa_texto,
        'nota': e.nota_cliente,
        'fecha_estimada': e.fecha_estimada.isoformat() if e.fecha_estimada else None,
        'tiene_factura': e.tiene_factura,
        'cuenta_origen': e.cuenta_origen,
        'categoria': e.categoria_servicio,
        'ultima_actualizacion': (eventos[0].fecha if eventos else e.fecha_actualizacion).isoformat(),
        'cliente_id': e.comprador_id,
    }
    if historial:
        datos['historial'] = [
            {'etapa': ev.etapa, 'etapa_texto': ev.get_etapa_display(), 'fecha': ev.fecha.isoformat(), 'nota': ev.nota}
            for ev in eventos
        ]
    return datos


def buscar_paquetes(texto):
    """Busca por tracking de la tienda, guía aérea (DAIREC…) o número de bodega (WH)."""
    q = re.sub(r'[\s\-]', '', (texto or '').upper())
    if len(q) < 6:
        return Envio.objects.none()
    filtro = Q(tracking_tienda__iexact=q) | Q(guia_aerea__iexact=q) | Q(hawb__iexact=q)
    if len(q) >= 10:
        # El cliente a veces copia solo una parte del tracking
        filtro |= Q(tracking_tienda__icontains=q)
    return (Envio.objects.filter(filtro).select_related('comprador')
            .prefetch_related('productos', 'eventos').order_by('-fecha_actualizacion')[:5])
