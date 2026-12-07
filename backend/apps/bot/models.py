"""Memoria del bot de WhatsApp (n8n). Vive aquí y no en n8n porque n8n no comparte datos
entre ejecuciones simultáneas: con una base de datos se pueden agrupar los mensajes que el
cliente manda en ráfaga y evitar respuestas dobles."""
from django.conf import settings
from django.db import models


class MensajeBot(models.Model):
    """Cada mensaje entrante de Kommo. kommo_id único = no se procesa dos veces."""
    kommo_id = models.CharField(max_length=80, unique=True)
    lead_id = models.CharField(max_length=30, db_index=True)
    texto = models.TextField(blank=True, default='')
    tipo = models.CharField(max_length=20, blank=True, default='')
    adjunto = models.URLField(max_length=1000, blank=True, default='')
    recibido = models.DateTimeField(auto_now_add=True)
    procesado = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = 'bot_mensaje'
        verbose_name = 'Mensaje recibido'
        verbose_name_plural = 'Mensajes recibidos'
        ordering = ['-id']

    def __str__(self):
        return f"Lead {self.lead_id}: {self.texto[:40]}"


class ConversacionBot(models.Model):
    """Estado de la conversación de un lead (lo que el bot ya sabe y si está en pausa)."""
    lead_id = models.CharField(max_length=30, unique=True)
    cliente = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='conversaciones_bot')
    datos = models.JSONField(default=dict, blank=True)
    pausa_hasta = models.DateTimeField(null=True, blank=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'bot_conversacion'
        verbose_name = 'Conversación'
        verbose_name_plural = 'Conversaciones'
        ordering = ['-actualizado']

    def __str__(self):
        return f"Lead {self.lead_id}"


class RegistroBot(models.Model):
    """Una línea por respuesta del bot, para el reporte diario."""
    lead_id = models.CharField(max_length=30, db_index=True)
    cliente = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='registros_bot')
    intencion = models.CharField(max_length=30, blank=True, default='')
    resultado = models.CharField(max_length=30, blank=True, default='')
    resumen = models.TextField(blank=True, default='')
    creado = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'bot_registro'
        verbose_name = 'Registro del bot'
        verbose_name_plural = 'Registros del bot'
        ordering = ['-creado']

    def __str__(self):
        return f"Lead {self.lead_id}: {self.intencion} → {self.resultado}"
