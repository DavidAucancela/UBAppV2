"""Aviso al cliente por WhatsApp cuando un paquete cambia de etapa.

UBApp le avisa a n8n (N8N_WEBHOOK_ESTADOS) y n8n le escribe al cliente por Kommo.
Se manda en un hilo aparte, después de guardar, para no demorar el panel."""
import logging
import threading

import requests
from django.conf import settings
from django.db import close_old_connections, transaction
from django.dispatch import receiver

from apps.archivos.models import Envio, EventoEnvio, etapa_cambiada

from .datos import cliente_json, paquete_json

logger = logging.getLogger(__name__)


@receiver(etapa_cambiada, sender=Envio, dispatch_uid='bot_aviso_etapa')
def avisar_cambio_etapa(sender, envio, etapa_anterior, **kwargs):
    url = getattr(settings, 'N8N_WEBHOOK_ESTADOS', '')
    evento = envio.eventos.first()
    if not url:
        if evento:
            EventoEnvio.objects.filter(pk=evento.pk).update(aviso='sin aviso: falta N8N_WEBHOOK_ESTADOS')
        return

    payload = {
        'evento': 'cambio_etapa',
        'etapa_anterior': etapa_anterior,
        'paquete': paquete_json(envio, historial=False),
        'cliente': cliente_json(envio.comprador, con_paquetes=False),
    }
    evento_id = evento.pk if evento else None

    def enviar():
        resultado = ''
        try:
            r = requests.post(url, json=payload, timeout=10,
                              headers={'X-Bot-Token': getattr(settings, 'BOT_API_TOKEN', '')})
            resultado = f'enviado ({r.status_code})' if r.status_code < 300 else f'error {r.status_code}'
        except Exception as exc:  # el aviso nunca debe romper el panel
            resultado = f'error: {exc}'[:120]
            logger.warning(f'Aviso de etapa no enviado ({envio.hawb}): {exc}')
        finally:
            try:
                if evento_id:
                    EventoEnvio.objects.filter(pk=evento_id).update(aviso=resultado[:120])
            finally:
                close_old_connections()

    transaction.on_commit(lambda: threading.Thread(target=enviar, daemon=True).start())
