from django.contrib import admin

from .models import ConversacionBot, MensajeBot, RegistroBot


@admin.register(RegistroBot)
class RegistroBotAdmin(admin.ModelAdmin):
    list_display = ['creado', 'lead_id', 'cliente', 'intencion', 'resultado', 'resumen']
    list_filter = ['intencion', 'resultado', 'creado']
    search_fields = ['lead_id', 'resumen', 'cliente__nombre']


@admin.register(ConversacionBot)
class ConversacionBotAdmin(admin.ModelAdmin):
    list_display = ['lead_id', 'cliente', 'pausa_hasta', 'actualizado']
    search_fields = ['lead_id', 'cliente__nombre']


@admin.register(MensajeBot)
class MensajeBotAdmin(admin.ModelAdmin):
    list_display = ['recibido', 'lead_id', 'tipo', 'texto', 'procesado']
    list_filter = ['procesado', 'tipo']
    search_fields = ['lead_id', 'texto']
