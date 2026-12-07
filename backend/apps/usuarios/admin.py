from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Usuario

@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    """Admin personalizado para el modelo Usuario"""
    # Usar is_active (campo heredado de AbstractUser) en lugar de es_activo (propiedad)
    list_display = ['username', 'nombre', 'casillero', 'correo', 'telefono', 'servicios_habilitados', 'rol', 'is_active', 'fecha_creacion']
    list_filter = ['is_active', 'rol', 'fecha_creacion']
    search_fields = ['username', 'nombre', 'correo', 'cedula', 'casillero', 'telefono']
    ordering = ['-fecha_creacion']
    
    # El modelo eliminó first_name, last_name y email: se arman los grupos sin esos campos
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Información Personal', {
            'fields': ('nombre', 'correo', 'cedula', 'rol', 'telefono', 'fecha_nacimiento', 'direccion')
        }),
        ('Courier', {
            'fields': ('casillero', 'servicios_habilitados', 'ciudad', 'provincia')
        }),
        ('Permisos', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Fechas', {'fields': ('last_login', 'date_joined')}),
    )
    
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Información Personal', {
            'fields': ('nombre', 'correo', 'cedula', 'rol', 'telefono', 'fecha_nacimiento', 'direccion')
        }),
    )
