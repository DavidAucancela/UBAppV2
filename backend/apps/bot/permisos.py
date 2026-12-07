import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission


class TokenBot(BasePermission):
    """Solo deja pasar peticiones con la cabecera X-Bot-Token igual a BOT_API_TOKEN."""
    message = 'Falta la cabecera X-Bot-Token o no es válida.'

    def has_permission(self, request, view):
        esperado = getattr(settings, 'BOT_API_TOKEN', '') or ''
        recibido = request.headers.get('X-Bot-Token', '') or ''
        return bool(esperado) and hmac.compare_digest(esperado, recibido)
