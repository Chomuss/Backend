from django.db import models

class ReportKind(models.TextChoices):
    SQL = "SQL", "SQL (consulta)"
    ORM = "ORM", "ORM (queryset)"
    CUSTOM = "CUSTOM", "Personalizado (servicio)"

class RunStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    RUNNING = "RUNNING", "Ejecutando"
    SUCCESS = "SUCCESS", "Éxito"
    FAILED = "FAILED", "Falló"

class DeliveryChannel(models.TextChoices):
    EMAIL = "EMAIL", "Email"
    WEBHOOK = "WEBHOOK", "Webhook"
    LOCAL = "LOCAL", "Almacenamiento local"
    S3 = "S3", "Amazon S3"

class ExportFormat(models.TextChoices):
    CSV = "csv", "CSV"
    XLSX = "xlsx", "Excel (XLSX)"
    PDF = "pdf", "PDF"
