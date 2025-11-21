from django.apps import AppConfig


class SalasConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "salas"

    def ready(self):
        from .models import signals
