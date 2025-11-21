from __future__ import annotations
import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sis_escolar.settings")

app = Celery("sis_escolar")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()  # busca tasks.py en apps de INSTALLED_APPS

@app.task(bind=True)
def debug_task(self):
    print(f"Celery OK: {self.request!r}")
