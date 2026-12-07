from django.contrib import admin
from .models import Envio, Producto, Tarifa, ImportacionExcel, EventoEnvio

class ProductoInline(admin.TabularInline):
    """Inline para productos en envíos"""
    model = Producto
    extra = 1
    fields = ['descripcion', 'peso', 'cantidad', 'valor', 'categoria', 'costo_envio']
    readonly_fields = ['costo_envio']

class EventoEnvioInline(admin.TabularInline):
    """Historial de etapas (solo lectura)"""
    model = EventoEnvio
    extra = 0
    can_delete = False
    fields = ['fecha', 'etapa', 'nota', 'origen', 'aviso']
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Envio)
class EnvioAdmin(admin.ModelAdmin):
    """Admin para el modelo Envío. La etapa se cambia directo desde la lista y eso avisa al cliente."""
    list_display = ['hawb', 'tracking_tienda', 'comprador', 'etapa', 'nota_cliente', 'guia_aerea', 'tiene_factura', 'fecha_actualizacion']
    list_editable = ['etapa', 'nota_cliente']
    list_filter = ['etapa', 'estado', 'cuenta_origen', 'tiene_factura', 'fecha_emision']
    search_fields = ['hawb', 'tracking_tienda', 'guia_aerea', 'comprador__nombre', 'comprador__cedula', 'comprador__casillero']
    ordering = ['-fecha_actualizacion']
    readonly_fields = ['estado', 'fecha_emision', 'fecha_creacion', 'fecha_actualizacion', 'costo_servicio']
    
    fieldsets = (
        ('Información Básica', {
            'fields': ('hawb', 'comprador', 'estado')
        }),
        ('Courier', {
            'fields': ('etapa', 'nota_cliente', 'fecha_estimada', 'tracking_tienda', 'tienda', 'guia_aerea',
                       'cuenta_origen', 'categoria_servicio', 'tiene_factura', 'factura_url')
        }),
        ('Totales', {
            'fields': ('peso_total', 'cantidad_total', 'valor_total', 'costo_servicio'),
            'classes': ('collapse',)
        }),
        ('Información Adicional', {
            'fields': ('observaciones', 'fecha_emision', 'fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',)
        }),
    )
    
    inlines = [ProductoInline, EventoEnvioInline]

@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    """Admin para el modelo Producto"""
    list_display = ['descripcion', 'envio', 'categoria', 'peso', 'cantidad', 'valor', 'costo_envio']
    list_filter = ['categoria', 'fecha_creacion', 'envio__estado']
    search_fields = ['descripcion', 'envio__hawb']
    ordering = ['-fecha_creacion']
    readonly_fields = ['fecha_creacion', 'fecha_actualizacion', 'costo_envio']
    
    fieldsets = (
        ('Información del Producto', {
            'fields': ('descripcion', 'peso', 'cantidad', 'valor', 'categoria', 'costo_envio')
        }),
        ('Envío', {
            'fields': ('envio',)
        }),
        ('Fechas', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Tarifa)
class TarifaAdmin(admin.ModelAdmin):
    """Admin para el modelo Tarifa"""
    list_display = ['categoria', 'peso_minimo', 'peso_maximo', 'precio_por_kg', 'cargo_base', 'activa']
    list_filter = ['categoria', 'activa', 'fecha_creacion']
    search_fields = ['categoria']
    ordering = ['categoria', 'peso_minimo']
    readonly_fields = ['fecha_creacion', 'fecha_actualizacion']
    
    fieldsets = (
        ('Configuración de Tarifa', {
            'fields': ('categoria', 'peso_minimo', 'peso_maximo', 'precio_por_kg', 'cargo_base', 'activa')
        }),
        ('Fechas', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',)
        }),
    )


@admin.register(ImportacionExcel)
class ImportacionExcelAdmin(admin.ModelAdmin):
    """Admin para el modelo ImportacionExcel"""
    list_display = ['nombre_original', 'usuario', 'estado', 'total_registros', 'registros_validos', 'registros_errores', 'fecha_creacion']
    list_filter = ['estado', 'fecha_creacion', 'usuario']
    search_fields = ['nombre_original', 'usuario__nombre', 'usuario__cedula']
    ordering = ['-fecha_creacion']
    readonly_fields = [
        'nombre_original', 'usuario', 'estado', 'total_registros', 'registros_validos',
        'registros_errores', 'registros_duplicados', 'registros_procesados',
        'errores_validacion', 'mensaje_resultado', 'fecha_creacion', 'fecha_actualizacion', 'fecha_completado'
    ]
    
    fieldsets = (
        ('Información del Archivo', {
            'fields': ('archivo', 'nombre_original', 'usuario', 'estado')
        }),
        ('Estadísticas', {
            'fields': ('total_registros', 'registros_validos', 'registros_errores', 'registros_duplicados', 'registros_procesados'),
        }),
        ('Configuración', {
            'fields': ('columnas_mapeadas', 'registros_seleccionados'),
            'classes': ('collapse',)
        }),
        ('Resultados', {
            'fields': ('mensaje_resultado', 'errores_validacion'),
            'classes': ('collapse',)
        }),
        ('Fechas', {
            'fields': ('fecha_creacion', 'fecha_actualizacion', 'fecha_completado'),
            'classes': ('collapse',)
        }),
    )
    
    def has_add_permission(self, request):
        """No permitir crear importaciones desde el admin"""
        return False
    
    def has_change_permission(self, request, obj=None):
        """Solo permitir ver, no editar"""
        return False
