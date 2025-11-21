from django.apps import AppConfig


class MatriculasConfig(AppConfig):
    name = "matriculas"
    def ready(self):
        from .models import signals