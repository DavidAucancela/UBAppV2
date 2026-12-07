from django.apps import AppConfig


class BotConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.bot'
    verbose_name = 'Bot de WhatsApp'

    def ready(self):
        # Conecta el aviso al cliente cuando un paquete cambia de etapa
        from . import avisos  # noqa: F401
