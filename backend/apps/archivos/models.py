from django.db import models
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from decimal import Decimal, ROUND_HALF_UP
import json
from django.dispatch import Signal
from apps.core.models import SoftDeleteModel

Usuario = get_user_model()

# Se envía cuando un paquete cambia de etapa (argumentos: envio, etapa_anterior)
etapa_cambiada = Signal()


class Tarifa(models.Model):
    """Modelo para tarifas de envío por categoría y peso"""
    categoria = models.CharField(
        max_length=50,
        choices=[
            ('electronica', 'Electrónica'),
            ('ropa', 'Ropa'),
            ('hogar', 'Hogar'),
            ('deportes', 'Deportes'),
            ('otros', 'Otros'),
        ],
        verbose_name="Categoría"
    )
    peso_minimo = models.DecimalField(
        max_digits=8, 
        decimal_places=2, 
        verbose_name="Peso Mínimo (kg)",
        help_text="Peso mínimo en kilogramos para aplicar esta tarifa"
    )
    peso_maximo = models.DecimalField(
        max_digits=8, 
        decimal_places=2, 
        verbose_name="Peso Máximo (kg)",
        help_text="Peso máximo en kilogramos para aplicar esta tarifa"
    )
    precio_por_kg = models.DecimalField(
        max_digits=8, 
        decimal_places=2, 
        verbose_name="Precio por Kg ($)",
        help_text="Precio en dólares por kilogramo"
    )
    cargo_base = models.DecimalField(
        max_digits=8, 
        decimal_places=2, 
        default=0,
        verbose_name="Cargo Base ($)",
        help_text="Cargo fijo base para esta categoría y rango de peso"
    )
    activa = models.BooleanField(default=True, verbose_name="Activa")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'tarifa'
        verbose_name = 'Tarifa'
        verbose_name_plural = 'Tarifas'
        ordering = ['categoria', 'peso_minimo']
        unique_together = [['categoria', 'peso_minimo', 'peso_maximo']]

    def __str__(self):
        return f"{self.get_categoria_display()} - {self.peso_minimo}kg a {self.peso_maximo}kg: ${self.precio_por_kg}/kg"

    def clean(self):
        """Valida que peso_maximo sea mayor que peso_minimo"""
        from django.core.exceptions import ValidationError
        
        # Validación existente
        if self.peso_maximo <= self.peso_minimo:
            raise ValidationError("El peso máximo debe ser mayor que el peso mínimo")
        
        # NUEVA: Validar precio
        if self.precio_por_kg <= 0:
            raise ValidationError({
                'precio_por_kg': 'El precio por kg debe ser mayor que 0'
            })
        
        # NUEVA: Validar que no haya solapamiento con otras tarifas activas
        if self.pk:  # Si ya existe
            tarifas_solapadas = Tarifa.objects.filter(
                categoria=self.categoria,
                activa=True,
                peso_minimo__lt=self.peso_maximo,
                peso_maximo__gt=self.peso_minimo
            ).exclude(id=self.id)
        else:  # Si es nueva
            tarifas_solapadas = Tarifa.objects.filter(
                categoria=self.categoria,
                activa=True,
                peso_minimo__lt=self.peso_maximo,
                peso_maximo__gt=self.peso_minimo
            )
        
        if tarifas_solapadas.exists():
            raise ValidationError({
                'peso_minimo': 'Esta tarifa se solapa con otra tarifa activa de la misma categoría',
                'peso_maximo': 'Esta tarifa se solapa con otra tarifa activa de la misma categoría'
            })
            
    def calcular_costo(self, peso):
        """Calcula el costo para un peso dado"""
        return float(self.cargo_base) + (float(peso) * float(self.precio_por_kg))


# Etapas del courier (simulación Aeronet). Cada etapa corresponde a uno de los 4 estados generales,
# así las pantallas actuales siguen funcionando con "estado" y el bot usa el detalle de "etapa".
ETAPAS = [
    ('prealertado', 'En camino a Miami', 'pendiente'),
    ('en_bodega', 'Recibido en bodega Miami', 'pendiente'),
    ('consolidando', 'Instrucción recibida: consolidando', 'pendiente'),
    ('en_vuelo', 'En vuelo a Ecuador', 'en_transito'),
    ('en_aduana', 'En aduana', 'en_transito'),
    ('retenido', 'Retenido en aduana', 'en_transito'),
    ('en_servientrega', 'Entregado a Servientrega', 'en_transito'),
    ('entregado', 'Entregado', 'entregado'),
    ('cancelado', 'Cancelado', 'cancelado'),
]
ETAPA_CHOICES = [(codigo, nombre) for codigo, nombre, _ in ETAPAS]
ESTADO_POR_ETAPA = {codigo: estado for codigo, _, estado in ETAPAS}
# Si alguien cambia solo el estado general (pantallas antiguas), se ajusta la etapa a la más cercana.
ETAPA_POR_ESTADO = {'pendiente': 'en_bodega', 'en_transito': 'en_vuelo', 'entregado': 'entregado', 'cancelado': 'cancelado'}


class Envio(SoftDeleteModel):
    """Modelo para gestionar envíos"""
    hawb = models.CharField(max_length=50, unique=True, verbose_name="HAWB")
    peso_total = models.DecimalField(max_digits=10, decimal_places=4, default=0, verbose_name="Peso Total")
    cantidad_total = models.IntegerField(default=0, verbose_name="Cantidad Total")
    valor_total = models.DecimalField(max_digits=12, decimal_places=4, default=0, verbose_name="Valor Total")
    costo_servicio = models.DecimalField(
        max_digits=12, 
        decimal_places=4, 
        default=0,
        verbose_name="Costo del Servicio",
        help_text="Costo calculado automáticamente según tarifas"
    )
    fecha_emision = models.DateTimeField(
        default=timezone.now,
        verbose_name="Fecha de Emisión"
    )
    
    # Relación con comprador
    comprador = models.ForeignKey(
        Usuario, 
        on_delete=models.CASCADE, 
        limit_choices_to={'rol': 4},  # Solo compradores
        verbose_name="Comprador"
    )
    
    # Campos adicionales
    estado = models.CharField(
        max_length=20,
        choices=[
            ('pendiente', 'Pendiente'),
            ('en_transito', 'En Tránsito'),
            ('entregado', 'Entregado'),
            ('cancelado', 'Cancelado'),
        ],
        default='pendiente',
        verbose_name="Estado"
    )

    # --- Courier (simulación Aeronet) ---
    etapa = models.CharField(
        max_length=20, choices=ETAPA_CHOICES, default='en_bodega', db_index=True, verbose_name="Etapa",
        help_text="Etapa detallada del courier. Al cambiarla se avisa al cliente por WhatsApp (si el aviso está configurado)."
    )
    tracking_tienda = models.CharField(
        max_length=60, blank=True, default='', db_index=True, verbose_name="Tracking de la tienda",
        help_text="Número de la tienda o transportista en EE. UU. (TBA…, 1Z…, 9400…)"
    )
    tienda = models.CharField(max_length=40, blank=True, default='', verbose_name="Tienda")
    guia_aerea = models.CharField(
        max_length=30, blank=True, default='', db_index=True, verbose_name="Guía aérea",
        help_text="Guía del envío a Ecuador (DAIREC…). Varios paquetes consolidados comparten la guía."
    )
    cuenta_origen = models.CharField(
        max_length=3, choices=[('DEC', 'DEC (cuenta Aeronet)'), ('EC', 'EC (cuenta antigua)')], default='DEC',
        verbose_name="Cuenta con la que llegó"
    )
    categoria_servicio = models.CharField(
        max_length=1, blank=True, default='', choices=[('B', 'Categoría B (4x4)'), ('C', 'Categoría C')],
        verbose_name="Categoría"
    )
    tiene_factura = models.BooleanField(default=False, verbose_name="Tiene factura")
    factura_url = models.URLField(max_length=1000, blank=True, default='', verbose_name="Factura (enlace)")
    nota_cliente = models.CharField(
        max_length=300, blank=True, default='', verbose_name="Nota para el cliente",
        help_text="Detalle que el bot puede contarle al cliente, por ejemplo: 'Aforo físico, aduana revisa trámites del 25 de octubre'"
    )
    fecha_estimada = models.DateField(null=True, blank=True, verbose_name="Fecha estimada",
                                      help_text="Llegada o entrega estimada")

    observaciones = models.TextField(blank=True, null=True, verbose_name="Observaciones")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'envio'
        verbose_name = 'Envío'
        verbose_name_plural = 'Envíos'
        ordering = ['-fecha_emision']
        indexes = [
            models.Index(fields=['hawb']),  # Búsqueda por HAWB
            models.Index(fields=['comprador', 'fecha_emision']),  # Filtros comunes
            models.Index(fields=['estado', 'fecha_emision']),  # Filtros por estado
            models.Index(fields=['-fecha_emision']),  # Ordenamiento
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Valores al cargar, para saber en save() si cambió la etapa o el estado
        self._etapa_inicial = self.__dict__.get('etapa')
        self._estado_inicial = self.__dict__.get('estado')

    def __str__(self):
        return f"HAWB: {self.hawb} - {self.comprador.nombre}"

    @property
    def etapa_texto(self):
        return dict(ETAPA_CHOICES).get(self.etapa, self.etapa)

    def calcular_totales(self):
        """Calcula los totales en memoria sin persistir. Usar actualizar_totales() para guardar."""
        productos = self.productos.all()
        peso_total_calculado = sum(
            (Decimal(str(p.peso)) * Decimal(str(p.cantidad)) for p in productos),
            Decimal('0')
        )
        self.peso_total = peso_total_calculado.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self.cantidad_total = sum(p.cantidad for p in productos)
        valor_total_calculado = sum(
            (Decimal(str(p.valor)) * Decimal(str(p.cantidad)) for p in productos),
            Decimal('0')
        )
        self.valor_total = valor_total_calculado.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self.costo_servicio = self.calcular_costo_servicio()

    def actualizar_totales(self):
        """Calcula los totales y los persiste en la BD."""
        self.calcular_totales()
        self.save(update_fields=['peso_total', 'cantidad_total', 'valor_total', 'costo_servicio'])
    
    def calcular_costo_servicio(self):
        """Calcula el costo del servicio basado en productos y tarifas"""
        # OPTIMIZACIÓN: Cargar todas las tarifas activas una sola vez
        tarifas_activas = list(Tarifa.objects.filter(activa=True))
        
        # Organizar tarifas por categoría para búsqueda rápida
        tarifas_por_categoria = {}
        for tarifa in tarifas_activas:
            if tarifa.categoria not in tarifas_por_categoria:
                tarifas_por_categoria[tarifa.categoria] = []
            tarifas_por_categoria[tarifa.categoria].append(tarifa)
        
        costo_total = Decimal('0.0')
        productos = self.productos.all()  # Ya optimizado con prefetch_related
        
        # Lista para actualizar productos en batch
        productos_a_actualizar = []
        
        for producto in productos:
            tarifa_aplicable = None
            tarifas_categoria = tarifas_por_categoria.get(producto.categoria, [])
            
            # Buscar tarifa aplicable para este peso específico
            for tarifa in tarifas_categoria:
                if tarifa.peso_minimo <= producto.peso <= tarifa.peso_maximo:
                    tarifa_aplicable = tarifa
                    break  # Usar la primera tarifa que coincida
            
            if tarifa_aplicable:
                # Calcular costo para este producto (asegurar que sea Decimal)
                costo_producto_decimal = Decimal(str(tarifa_aplicable.calcular_costo(producto.peso))) * Decimal(str(producto.cantidad))
                costo_total += costo_producto_decimal
                costo_producto = float(costo_producto_decimal)  # Para guardar en producto.costo_envio
                # Guardar el costo en el producto para referencia
                producto.costo_envio = costo_producto
                productos_a_actualizar.append(producto)
            else:
                # Si no hay tarifa, mantener costo en 0
                producto.costo_envio = 0
                productos_a_actualizar.append(producto)
        
        # OPTIMIZACIÓN: Actualizar productos en batch
        if productos_a_actualizar:
            Producto.objects.bulk_update(productos_a_actualizar, ['costo_envio'])
        
        # Redondear a 4 decimales para cumplir con la restricción del campo DecimalField (decimal_places=4)
        # Convertir a Decimal y redondear
        if isinstance(costo_total, Decimal):
            return costo_total.quantize(Decimal('0.0001'))
        else:
            return Decimal(str(costo_total)).quantize(Decimal('0.0001'))
    
    def clean(self):
        """Validaciones adicionales del modelo"""
        from django.core.exceptions import ValidationError
        
        # Solo validar totales si el envío ya está guardado y tiene productos
        # Esto permite crear envíos con totales en 0 que se calcularán después
        tiene_productos = self.pk and self.productos.exists()
        
        if tiene_productos:
            # Validar peso total (solo si el envío ya tiene productos)
            if self.peso_total is not None and self.peso_total <= 0:
                raise ValidationError({
                    'peso_total': 'El peso total debe ser mayor que 0'
                })
            
            # Validar cantidad total (solo si el envío ya tiene productos)
            if self.cantidad_total is not None and self.cantidad_total <= 0:
                raise ValidationError({
                    'cantidad_total': 'La cantidad total debe ser mayor que 0'
                })
        
        # Validar valor total (siempre, pero solo si no es None)
        if self.valor_total is not None and self.valor_total < 0:
            raise ValidationError({
                'valor_total': 'El valor total no puede ser negativo'
            })
        
        # Validar que tenga productos (si ya está guardado). Un paquete prealertado todavía no los tiene.
        if self.pk and self.etapa != 'prealertado' and not self.productos.exists():
            raise ValidationError(
                'Un envío debe tener al menos un producto'
            )
        
        # Validar que el comprador sea realmente un comprador
        if self.comprador and self.comprador.rol != Usuario.COMPRADOR:
            raise ValidationError({
                'comprador': 'El comprador debe tener rol de Comprador (4)'
            })
    
    def save(self, *args, **kwargs):
        if self.peso_total is not None:
            self.peso_total = Decimal(str(self.peso_total)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if self.valor_total is not None:
            self.valor_total = Decimal(str(self.valor_total)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        # Mantener "estado" (4 valores) y "etapa" (detalle del courier) de acuerdo
        nuevo = self._state.adding
        etapa_anterior = None if nuevo else self._etapa_inicial
        etapa_cambio = nuevo or self.etapa != self._etapa_inicial
        if etapa_cambio:
            self.estado = ESTADO_POR_ETAPA.get(self.etapa, self.estado)
        elif self.estado != self._estado_inicial and ESTADO_POR_ETAPA.get(self.etapa) != self.estado:
            self.etapa = ETAPA_POR_ESTADO.get(self.estado, self.etapa)
            etapa_cambio = self.etapa != self._etapa_inicial
        update_fields = kwargs.get('update_fields')
        if etapa_cambio and update_fields is not None:
            kwargs['update_fields'] = list(set(update_fields) | {'etapa', 'estado'})

        self.full_clean()
        super().save(*args, **kwargs)

        if etapa_cambio:
            EventoEnvio.objects.create(
                envio=self, etapa=self.etapa, nota=self.nota_cliente,
                origen=getattr(self, '_origen_cambio', 'panel')
            )
            # El bot escucha esta señal para avisar al cliente (salvo cargas de datos de prueba)
            if not nuevo and not getattr(self, '_sin_aviso', False):
                etapa_cambiada.send(sender=Envio, envio=self, etapa_anterior=etapa_anterior)
        self._etapa_inicial = self.etapa
        self._estado_inicial = self.estado


class EventoEnvio(models.Model):
    """Historial de etapas de un paquete (lo que el bot cuenta como 'llegó a Miami el 10 de noviembre')."""
    envio = models.ForeignKey(Envio, on_delete=models.CASCADE, related_name='eventos', verbose_name="Envío")
    etapa = models.CharField(max_length=20, choices=ETAPA_CHOICES, verbose_name="Etapa")
    nota = models.CharField(max_length=300, blank=True, default='', verbose_name="Nota")
    origen = models.CharField(max_length=20, default='panel', verbose_name="Origen",
                              help_text="panel, bot, demo o sistema")
    aviso = models.CharField(max_length=120, blank=True, default='', verbose_name="Aviso al cliente",
                             help_text="Resultado del aviso por WhatsApp")
    fecha = models.DateTimeField(default=timezone.now, verbose_name="Fecha")

    class Meta:
        db_table = 'envio_evento'
        verbose_name = 'Evento de envío'
        verbose_name_plural = 'Eventos de envío'
        ordering = ['-fecha', '-id']

    def __str__(self):
        return f"{self.envio.hawb}: {self.get_etapa_display()} ({self.fecha:%d/%m/%Y})"


class Producto(models.Model):
    """Modelo para productos en envíos"""
    descripcion = models.CharField(max_length=200, verbose_name="Descripción")
    peso = models.DecimalField(max_digits=8, decimal_places=4, verbose_name="Peso")
    cantidad = models.IntegerField(verbose_name="Cantidad")
    valor = models.DecimalField(max_digits=10, decimal_places=4, verbose_name="Valor")
    costo_envio = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0,
        verbose_name="Costo de Envío",
        help_text="Costo calculado según tarifa de categoría y peso"
    )
    
    # Relación con envío
    envio = models.ForeignKey(
        Envio, 
        on_delete=models.CASCADE, 
        related_name='productos',
        verbose_name="Envío"
    )
    
    # Campos adicionales
    categoria = models.CharField(
        max_length=50,
        choices=[
            ('electronica', 'Electrónica'),
            ('ropa', 'Ropa'),
            ('hogar', 'Hogar'),
            ('deportes', 'Deportes'),
            ('otros', 'Otros'),
        ],
        default='otros',
        verbose_name="Categoría"
    )
    
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'producto'
        verbose_name = 'Producto'
        verbose_name_plural = 'Productos'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['envio', 'categoria']),  # Filtros comunes
            models.Index(fields=['categoria']),  # Búsqueda por categoría
        ]

    def __str__(self):
        return f"{self.descripcion} - {self.envio.hawb}"

    def clean(self):
        """Validaciones adicionales del modelo"""
        from django.core.exceptions import ValidationError
        
        # Validar peso
        if self.peso <= 0:
            raise ValidationError({
                'peso': 'El peso debe ser mayor que 0'
            })
        
        # Validar cantidad
        if self.cantidad <= 0:
            raise ValidationError({
                'cantidad': 'La cantidad debe ser mayor que 0'
            })
        
        # Validar valor
        if self.valor < 0:
            raise ValidationError({
                'valor': 'El valor no puede ser negativo'
            })
        
        # Validar descripción
        if not self.descripcion or len(self.descripcion.strip()) < 3:
            raise ValidationError({
                'descripcion': 'La descripción debe tener al menos 3 caracteres'
            })
    
    def save(self, *args, **kwargs):
        if self.peso is not None:
            self.peso = Decimal(str(self.peso)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if self.valor is not None:
            self.valor = Decimal(str(self.valor)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self.full_clean()
        super().save(*args, **kwargs)

class ImportacionExcel(models.Model):
    """Modelo para gestionar importaciones de archivos Excel"""
    
    ESTADO_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('validando', 'Validando'),
        ('validado', 'Validado'),
        ('procesando', 'Procesando'),
        ('completado', 'Completado'),
        ('error', 'Error'),
    ]
    
    # Información del archivo
    archivo = models.FileField(
        upload_to='importaciones/%Y/%m/',
        verbose_name="Archivo Excel"
    )
    nombre_original = models.CharField(
        max_length=255,
        verbose_name="Nombre Original del Archivo"
    )
    
    # Estado de la importación
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='pendiente',
        verbose_name="Estado"
    )
    
    # Usuario que realizó la importación
    usuario = models.ForeignKey(
        Usuario,
        on_delete=models.CASCADE,
        related_name='importaciones',
        verbose_name="Usuario"
    )
    
    # Estadísticas de la importación
    total_registros = models.IntegerField(
        default=0,
        verbose_name="Total de Registros"
    )
    registros_validos = models.IntegerField(
        default=0,
        verbose_name="Registros Válidos"
    )
    registros_errores = models.IntegerField(
        default=0,
        verbose_name="Registros con Errores"
    )
    registros_duplicados = models.IntegerField(
        default=0,
        verbose_name="Registros Duplicados"
    )
    registros_procesados = models.IntegerField(
        default=0,
        verbose_name="Registros Procesados"
    )
    
    # Detalles de validación y errores
    errores_validacion = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Errores de Validación",
        help_text="Detalles de errores encontrados durante la validación"
    )
    
    # Configuración de importación
    columnas_mapeadas = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Mapeo de Columnas",
        help_text="Mapeo entre columnas del Excel y campos del modelo"
    )
    
    registros_seleccionados = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Índices de Registros Seleccionados",
        help_text="Lista de índices de registros que se importarán"
    )
    
    # Resultados
    mensaje_resultado = models.TextField(
        blank=True,
        null=True,
        verbose_name="Mensaje de Resultado"
    )
    
    # Fechas
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    fecha_completado = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Fecha de Completado"
    )
    
    class Meta:
        db_table = 'archivo'
        verbose_name = 'Importación de Excel'
        verbose_name_plural = 'Importaciones de Excel'
        ordering = ['-fecha_creacion']
    
    
    def __str__(self):
        return f"{self.nombre_original} - {self.get_estado_display()} ({self.fecha_creacion.strftime('%d/%m/%Y %H:%M')})"
    
    def marcar_como_completado(self):
        """Marca la importación como completada"""
        from django.utils import timezone
        self.estado = 'completado'
        self.fecha_completado = timezone.now()
        self.save()
    
    def agregar_error(self, fila, columna, mensaje):
        """Agrega un error de validación"""
        if not isinstance(self.errores_validacion, dict):
            self.errores_validacion = {}
        
        clave_fila = f"fila_{fila}"
        if clave_fila not in self.errores_validacion:
            self.errores_validacion[clave_fila] = []
        
        self.errores_validacion[clave_fila].append({
            'columna': columna,
            'mensaje': mensaje
        })
        self.registros_errores += 1
