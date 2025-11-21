from django.apps import AppConfig


class ObservacionesConfig(AppConfig):
    name = "observaciones"

    def ready(self):
        from .models import signals
