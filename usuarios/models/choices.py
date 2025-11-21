from __future__ import annotations
from django.db import models

"""
Catálogos transversales para el dominio escolar.
Mantiene códigos estables (no cambiar valores existentes sin migración).
"""

# =========================
# Datos personales
# =========================
class Gender(models.TextChoices):
    NOT_SPECIFIED = "NS", "No especifica"
    FEMALE = "F", "Femenino"
    MALE = "M", "Masculino"
    OTHER = "O", "Otro"


class MaritalStatus(models.TextChoices):
    NOT_SPECIFIED = "NS", "No especifica"
    SINGLE = "S", "Soltero/a"
    MARRIED = "C", "Casado/a"
    DIVORCED = "D", "Divorciado/a"
    WIDOWED = "VS", "Viudo/a"
    CIVIL_UNION = "U", "Unión civil"


class IdType(models.TextChoices):
    RUT = "RUT", "RUT"
    PASSPORT = "PAS", "Pasaporte"
    FOREIGN_ID = "EXI", "Identificación extranjera"


# =========================
# Contacto
# =========================
class PhoneType(models.TextChoices):
    MOBILE = "MOB", "Móvil"
    HOME = "HOM", "Casa"
    WORK = "WRK", "Trabajo"
    OTHER = "OTH", "Otro"


class EmailType(models.TextChoices):
    PERSONAL = "PER", "Personal"
    WORK = "WRK", "Trabajo"
    OTHER = "OTH", "Otro"


class ContactPref(models.TextChoices):
    ANY = "ANY", "Cualquiera"
    PHONE_FIRST = "PH1", "Prefiere teléfono"
    EMAIL_FIRST = "EM1", "Prefiere email"
    SMS_ONLY = "SMS", "Solo SMS"
    NONE = "NON", "No contactar (salvo urgencia)"


# =========================
# Roles rápidos / grupos
# =========================
class QuickRole(models.TextChoices):
    GUARDIAN = "GUA", "Apoderado/Tutor"
    TEACHER = "TCH", "Docente"
    STAFF_AUX = "STF", "Personal no-docente"


class StaffArea(models.TextChoices):
    NONE = "NON", "Sin área"
    UTP = "UTP", "UTP"
    DIRECCION = "DIR", "Dirección"
    CONVIVENCIA = "CON", "Convivencia/Inspectoría"
    ORIENTACION = "ORI", "Orientación/Psicosocial"
    BODEGA = "BOD", "Bodega/Inventario"
    TI = "TI", "Tecnologías"
    ADMIN = "ADM", "Administración"


# =========================
# Relación con estudiante
# =========================
class GuardianRelation(models.TextChoices):
    MOTHER = "MOT", "Madre"
    FATHER = "FAT", "Padre"
    GRANDPARENT = "GRP", "Abuelo/a"
    AUNT_UNCLE = "AUN", "Tío/a"
    SIBLING = "SIB", "Hermano/a"
    TUTOR = "TUT", "Tutor legal"
    OTHER = "OTH", "Otro"


# =========================
# Estado de cuenta y 2FA
# =========================
class AccountStatus(models.TextChoices):
    ACTIVE = "ACT", "Activa"
    SUSPENDED = "SUS", "Suspendida"
    LOCKED = "LCK", "Bloqueada"
    INVITED = "INV", "Invitada (pendiente)"
    DEACTIVATED = "DAC", "Desactivada"


class TwoFAStatus(models.TextChoices):
    DISABLED = "OFF", "Desactivado"
    ENABLED = "ON", "Activado"
    ENFORCED = "REQ", "Obligatorio"


__all__ = [
    "Gender",
    "MaritalStatus",
    "IdType",
    "PhoneType",
    "EmailType",
    "ContactPref",
    "QuickRole",
    "StaffArea",
    "GuardianRelation",
    "AccountStatus",
    "TwoFAStatus",
]
