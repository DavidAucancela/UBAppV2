"""Carga clientes y paquetes inventados para simular el sistema de Aeronet.

Uso:  python manage.py cargar_demo_aeronet              (solo si no hay datos demo)
      python manage.py cargar_demo_aeronet --reiniciar  (borra los datos demo y los vuelve a crear)

Los clientes demo tienen correo @demo.aeronet.test. DEMO_TELEFONO (variable de entorno) es el
teléfono de "Ana Prueba", para que el bot lo reconozca al escribir desde ese WhatsApp."""
import os
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.archivos.models import Envio, EventoEnvio, Producto
from apps.usuarios.models import Usuario

DOMINIO = '@demo.aeronet.test'
LB_A_KG = Decimal('2.20462')


def cedula_valida(base9):
    """Completa el dígito verificador de una cédula ecuatoriana (módulo 10)."""
    suma = 0
    for i, d in enumerate(base9):
        v = int(d) * (2 if i % 2 == 0 else 1)
        suma += v - 9 if v >= 10 else v
    return base9 + str((10 - suma % 10) % 10)


# nombre, casillero, ciudad, provincia, servicios, dirección, paquetes
# paquete: tracking, tienda, descripción, libras, valor, [(etapa, días atrás, nota)], extras
CLIENTES = [
    ('Ana Prueba', 'DEC10001', 'Quito', 'Pichincha', '', '', [
        ('TBA312345678901', 'Amazon', 'Audífonos inalámbricos', 0.9, 45,
         [('prealertado', 6, ''), ('en_bodega', 2, '')], {}),
        ('1Z999AA10123456784', 'Nike', 'Zapatillas deportivas', 3.1, 89,
         [('en_bodega', 9, ''), ('consolidando', 7, ''), ('en_vuelo', 1, 'Llega a Quito en el vuelo del miércoles')],
         {'guia_aerea': 'DAIREC70011', 'tiene_factura': True, 'categoria_servicio': 'B', 'fecha_estimada': 4}),
    ]),
    ('María Fernanda Ruiz', 'DEC10002', 'Quito', 'Pichincha', 'B', 'Av. 6 de Diciembre N34-120', [
        ('TBA398765432100', 'Amazon', 'Licuadora', 7.5, 120,
         [('en_bodega', 16, ''), ('consolidando', 13, ''), ('en_vuelo', 11, ''),
          ('en_aduana', 9, 'Aforo físico: aduana está revisando trámites del 25 y 28 de octubre')],
         {'guia_aerea': 'DAIREC70002', 'tiene_factura': True, 'categoria_servicio': 'B'}),
    ]),
    ('Carlos Andrade', 'DEC10003', 'Guayaquil', 'Guayas', 'B', 'Cdla. Kennedy Norte, Mz. 5', [
        ('TBA355500011122', 'Amazon', 'Camisetas (3)', 1.2, 36,
         [('prealertado', 3, 'Amazon indica entrega entre el 18 y el 20 de noviembre')], {'fecha_estimada': 5}),
        ('9400111899223344556677', 'iHerb', 'Vitaminas', 2.0, 58,
         [('prealertado', 8, ''), ('en_bodega', 4, '')], {'tiene_factura': True}),
        ('TBA355500033344', 'Amazon', 'Cargador portátil', 0.8, 32,
         [('en_bodega', 6, ''), ('consolidando', 1, 'Esperando los demás paquetes para consolidar')],
         {'tiene_factura': True, 'categoria_servicio': 'B'}),
    ]),
    ('Lucía Paredes', 'DEC10004', 'Cuenca', 'Azuay', 'B', 'Calle Larga 7-45', [
        ('TBA377788899900', 'Amazon', 'Cafetera', 6.2, 95,
         [('en_bodega', 15, ''), ('en_vuelo', 10, ''), ('en_aduana', 8, ''),
          ('en_servientrega', 1, 'Guía Servientrega 1029384756')],
         {'guia_aerea': 'DAIREC69990', 'tiene_factura': True, 'categoria_servicio': 'B'}),
    ]),
    ('Jorge Salazar', 'DEC10005', 'Quito', 'Pichincha', 'B', 'Calle Japón E5-22', [
        ('TBA311122233344', 'Amazon', 'Perfumes (3)', 4.4, 180,
         [('en_bodega', 14, ''), ('en_vuelo', 9, ''),
          ('retenido', 6, 'Excedió el cupo anual de 4x4 ($1600). Hay que declararlo a nombre de otra persona.')],
         {'guia_aerea': 'DAIREC70005', 'tiene_factura': True, 'categoria_servicio': 'B'}),
    ]),
    ('Andrea Mora', 'DEC10006', 'Ambato', 'Tungurahua', '', '', [
        ('TBA322233344455', 'Shein', 'Ropa de bebé', 2.6, 64,
         [('en_bodega', 3, 'Llegó con la cuenta antigua EC10006')], {'cuenta_origen': 'EC'}),
    ]),
    ('Diego Cevallos', 'DEC10007', 'Loja', 'Loja', 'BC', 'Av. Universitaria 12-30', [
        ('1Z999AA10198765432', 'Apple', 'Celular iPhone 16 (nuevo)', 1.1, 829,
         [('en_bodega', 12, ''), ('en_vuelo', 8, ''),
          ('retenido', 5, 'Celular no homologado: aduana pide reconocimiento físico')],
         {'guia_aerea': 'DAIREC70007', 'tiene_factura': True, 'categoria_servicio': 'C'}),
        ('TBA366677788899', 'Amazon', 'Laptop', 5.5, 640,
         [('en_bodega', 40, ''), ('en_vuelo', 35, ''), ('entregado', 30, '')],
         {'guia_aerea': 'DAIREC69850', 'tiene_factura': True, 'categoria_servicio': 'C'}),
    ]),
    ('Paola Jiménez', 'DEC10008', 'Manta', 'Manabí', 'B', 'Barrio Umiña, calle 12', [
        ('TBA344455566677', 'Amazon', 'Juego de sábanas', 3.8, 52,
         [('en_bodega', 12, ''), ('en_vuelo', 8, ''), ('en_servientrega', 5, ''), ('entregado', 3, '')],
         {'guia_aerea': 'DAIREC69970', 'tiene_factura': True, 'categoria_servicio': 'B'}),
    ]),
    ('Rosa Vélez', 'DEC10009', 'Riobamba', 'Chimborazo', '', 'Av. Daniel León Borja 25-10', [
        ('TBA388899900011', 'Amazon', 'Zapatos de niña', 2.2, 38,
         [('prealertado', 7, ''), ('en_bodega', 3, '')], {'tiene_factura': True}),
    ]),
    ('Luis Ortega', 'DEC10010', 'Santo Domingo', 'Santo Domingo de los Tsáchilas', '', 'Av. Quito y Río Toachi', [
        ('TBA333444555666', 'Amazon', 'Reloj inteligente', 0.7, 79,
         [('prealertado', 5, ''), ('en_bodega', 1, '')], {}),
        ('TBA333444555777', 'Amazon', 'Funda de celular', 0.3, 15,
         [('prealertado', 2, 'Amazon indica entrega el 17 de noviembre')], {'fecha_estimada': 3}),
    ]),
]


class Command(BaseCommand):
    help = 'Carga clientes y paquetes demo de Aeronet (datos inventados)'

    def add_arguments(self, parser):
        parser.add_argument('--reiniciar', action='store_true', help='Borra los datos demo y los vuelve a crear')

    @transaction.atomic
    def handle(self, *args, **opts):
        demo = Usuario.objects.filter(correo__endswith=DOMINIO, rol=Usuario.COMPRADOR)
        if opts['reiniciar']:
            Envio.all_objects.filter(comprador__in=demo).delete()
            demo.delete()
        existentes = set(Usuario.objects.filter(casillero__in=[c[1] for c in CLIENTES]).values_list('casillero', flat=True))
        if len(existentes) == len(CLIENTES):
            self.stdout.write('Datos demo ya cargados (usa --reiniciar para volver a crearlos)')
            return

        ahora = timezone.now()
        telefono_prueba = ''.join(c for c in os.environ.get('DEMO_TELEFONO', '') if c.isdigit())
        creados = 0
        for i, (nombre, casillero, ciudad, provincia, servicios, direccion, paquetes) in enumerate(CLIENTES, start=1):
            if casillero in existentes:
                continue
            creados += 1
            n_wh = 20000 + i * 10
            u = Usuario.objects.create_user(
                username=casillero.lower(), correo=f'{casillero.lower()}{DOMINIO}', password=None,
                nombre=nombre, cedula=cedula_valida(f'17{i:02d}{i * 1111:05d}'[:9]), rol=Usuario.COMPRADOR,
                telefono=(telefono_prueba if i == 1 and telefono_prueba else f'09900000{i:02d}'),
                ciudad=ciudad, provincia=provincia, direccion=direccion or None,
                casillero=casillero, servicios_habilitados=servicios)

            for tracking, tienda, descripcion, libras, valor, etapas, extras in paquetes:
                extras = dict(extras)
                dias_estimada = extras.pop('fecha_estimada', None)
                e = Envio(hawb=f'WH{n_wh}', comprador=u, tracking_tienda=tracking, tienda=tienda,
                          etapa=etapas[0][0], nota_cliente=etapas[0][2], **extras)
                n_wh += 1
                if dias_estimada:
                    e.fecha_estimada = (ahora + timedelta(days=dias_estimada)).date()
                e._sin_aviso = True
                e._origen_cambio = 'demo'
                e.save()
                Producto.objects.create(envio=e, descripcion=descripcion, cantidad=1, valor=Decimal(str(valor)),
                                        peso=(Decimal(str(libras)) / LB_A_KG).quantize(Decimal('0.01')))
                e.actualizar_totales()
                for etapa, _, nota in etapas[1:]:
                    e.etapa, e.nota_cliente = etapa, nota
                    e.save()
                # Fechas del historial hacia atrás, como si hubiera pasado de verdad
                eventos = list(EventoEnvio.objects.filter(envio=e).order_by('id'))
                for ev, (_, dias, _) in zip(eventos, etapas):
                    ev.fecha = ahora - timedelta(days=dias, hours=3)
                    ev.save(update_fields=['fecha'])

        total = Envio.objects.filter(comprador__in=Usuario.objects.filter(correo__endswith=DOMINIO, rol=Usuario.COMPRADOR)).count()
        self.stdout.write(self.style.SUCCESS(f'✓ {creados} clientes demo nuevos ({total} paquetes demo en total)'))
