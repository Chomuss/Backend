from django.apps import AppConfig


class PdaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pda"

    def ready(self):
        from .models import signals 
