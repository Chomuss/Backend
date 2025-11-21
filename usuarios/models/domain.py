from __future__ import annotations

import re
from datetime import date
from typing import Optional

from django.contrib.auth.models import AbstractUser
from django.core import validators
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from ..services.validators import (
    normalize_email,
    normalize_rut as _normalize_rut,
    validate_rut as _validate_rut,
)
from .choices import (
    AccountStatus,
    ContactPref,
    Gender,
    MaritalStatus,
    StaffArea,
    TwoFAStatus,
)

# ======================================================
# Utilidades campo/avatar
# ======================================================

def avatar_upload_to(instance: "User", filename: str) -> str:
    from django.utils import timezone

    ts = timezone.localtime()
    return f"usuarios/{instance.id or 'new'}/{ts:%Y/%m}/{filename}"

_phone_validator = RegexValidator(
    regex=r"^[0-9+\-\s()]{6,20}$",
    message="Ingrese un teléfono válido (6–20 caracteres, dígitos, +, -, espacios, paréntesis).",
)

_RUT_FORMAT_RE = re.compile(r"^\d{7,8}-[\dkK]$")  # formato normalizado sin puntos


# ======================================================
# Modelo principal de usuario
# ======================================================

class User(AbstractUser):
    """
    Usuario institucional unificado.
    - Conserva username de AbstractUser.
    - Agrega campos personales/segmentación coherentes con el dominio.
    - Normaliza email y RUT; alinea is_active con account_status.
    """

    # Identificación
    rut = models.CharField(
        "RUT/ID",
        max_length=20,
        unique=True,
        null=True,
        blank=True,
        help_text="RUT normalizado: 12345678-9 (sin puntos).",
    )

    # Datos personales
    gender = models.CharField("Género", max_length=2, choices=Gender.choices, default=Gender.NOT_SPECIFIED)
    marital_status = models.CharField(
        "Estado civil", max_length=2, choices=MaritalStatus.choices, default=MaritalStatus.NOT_SPECIFIED
    )
    date_of_birth = models.DateField("Fecha de nacimiento", null=True, blank=True)

    # Contacto / preferencias
    phone = models.CharField("Teléfono", max_length=30, blank=True, default="", validators=[_phone_validator])
    alt_phone = models.CharField("Teléfono alternativo", max_length=30, blank=True, default="", validators=[_phone_validator])
    contact_pref = models.CharField("Preferencia de contacto", max_length=3, choices=ContactPref.choices, default=ContactPref.ANY)

    # Presentación
    avatar = models.ImageField("Avatar", upload_to=avatar_upload_to, null=True, blank=True)
    bio = models.TextField("Bio", blank=True, default="")
    language = models.CharField("Idioma preferido", max_length=10, blank=True, default="es-cl")
    timezone = models.CharField("Zona horaria", max_length=40, blank=True, default="America/Santiago")

    # Segmentación rápida
    is_guardian = models.BooleanField("Es apoderado/tutor", default=False)
    is_teacher = models.BooleanField("Es docente", default=False)
    is_staff_aux = models.BooleanField("Personal no-docente", default=False)
    staff_area = models.CharField("Área de trabajo", max_length=3, choices=StaffArea.choices, default=StaffArea.NONE)

    # Estado de cuenta / seguridad
    account_status = models.CharField("Estado de cuenta", max_length=3, choices=AccountStatus.choices, default=AccountStatus.ACTIVE)
    must_change_password = models.BooleanField("Debe cambiar contraseña", default=False)
    is_verified = models.BooleanField("Cuenta verificada", default=False)
    two_fa_status = models.CharField("2FA", max_length=3, choices=TwoFAStatus.choices, default=TwoFAStatus.DISABLED)

    class Meta:
        db_table = "usr_user"
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
        ordering = ("username",)
        indexes = [
            models.Index(fields=["username"], name="ix_usr_username"),
            models.Index(fields=["email"], name="ix_usr_email"),
            models.Index(fields=["rut"], name="ix_usr_rut"),
            models.Index(fields=["is_guardian", "is_teacher", "is_staff_aux"], name="ix_usr_roles"),
            models.Index(fields=["account_status"]),
            models.Index(fields=["staff_area"]),
            models.Index(Lower("email"), name="user_email_lower_idx"),
            models.Index(Lower("username"), name="user_username_lower_idx"),
        ]
        constraints = [
            # Fecha de nacimiento no futura
            models.CheckConstraint(
                check=Q(date_of_birth__lte=date.today()) | Q(date_of_birth__isnull=True),
                name="ck_usr_birth_not_future",
            ),
            # Email único case-insensitive cuando no es vacío
            models.UniqueConstraint(
                Lower("email"),
                name="uniq_email_ci_unique",
                condition=Q(email__isnull=False) & ~Q(email=""),
            ),
            # RUT normalizado o vacío
            models.CheckConstraint(
                name="ck_usr_rut_format",
                check=Q(rut__regex=r"^\d{7,8}-[\dkK]$") | Q(rut__isnull=True) | Q(rut=""),
            ),
            # Coherencia rol primario
            models.CheckConstraint(
                name="ck_usr_single_primary_role",
                check=~(
                    (Q(is_teacher=True) & Q(is_guardian=True)) |
                    (Q(is_teacher=True) & Q(is_staff_aux=True)) |
                    (Q(is_guardian=True) & Q(is_staff_aux=True))
                ),
            ),
            models.CheckConstraint(
                name="ck_usr_status_active_alignment",
                check=(
                    Q(account_status__in=[AccountStatus.SUSPENDED, AccountStatus.LOCKED, AccountStatus.DEACTIVATED], is_active=False)
                    | ~Q(account_status__in=[AccountStatus.SUSPENDED, AccountStatus.LOCKED, AccountStatus.DEACTIVATED])
                ),
            ),
        ]

    # --------- normalizaciones / validaciones ---------
    def clean(self) -> None:
        super().clean()
        # Email en minúsculas + validación de formato
        if self.email:
            self.email = normalize_email(self.email) or ""
            validators.EmailValidator(message="Email inválido.")(self.email)
        # RUT normalizado + verificación DV
        if self.rut:
            self.rut = _normalize_rut(self.rut) or ""
            if self.rut and not _RUT_FORMAT_RE.match(self.rut):
                raise validators.ValidationError({"rut": "Formato esperado: 12345678-9 (sin puntos)."})
            _validate_rut(self.rut)

        # Fecha de nacimiento validada por constraint; agregamos mensaje más claro aquí
        if self.date_of_birth and self.date_of_birth > date.today():
            raise validators.ValidationError({"date_of_birth": "Fecha futura no permitida."})

    def save(self, *args, **kwargs) -> None:
        # Normalizaciones idempotentes
        if self.email:
            self.email = normalize_email(self.email) or ""
        if self.rut:
            self.rut = _normalize_rut(self.rut) or ""

        if self.account_status in (AccountStatus.SUSPENDED, AccountStatus.LOCKED, AccountStatus.DEACTIVATED):
            self.is_active = False
        elif self.account_status in (AccountStatus.ACTIVE, AccountStatus.INVITED):
            self.is_active = True

        super().save(*args, **kwargs)

    # --------- propiedades de dominio ---------
    @property
    def full_name_or_username(self) -> str:
        full = self.get_full_name().strip()
        return full or self.username

    @property
    def age(self) -> Optional[int]:
        if not self.date_of_birth:
            return None
        today = date.today()
        years = today.year - self.date_of_birth.year
        if (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day):
            years -= 1
        return max(years, 0)

    @property
    def role_display(self) -> str:
        if self.is_teacher:
            return "Docente"
        if self.is_guardian:
            return "Apoderado/Tutor"
        if self.is_staff_aux:
            return "Personal no-docente"
        if self.is_staff:
            return "Staff"
        return "Usuario"

    def __str__(self) -> str:
        return self.full_name_or_username


# ======================================================
# Perfil
# ======================================================

class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    address = models.CharField("Dirección", max_length=255, blank=True)
    emergency_contact = models.CharField("Contacto de emergencia", max_length=100, blank=True)
    birth_city = models.CharField("Ciudad de nacimiento", max_length=100, blank=True)
    notes = models.TextField("Notas adicionales", blank=True, default="")

    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)

    class Meta:
        db_table = "usr_profile"
        verbose_name = "Perfil de usuario"
        verbose_name_plural = "Perfiles de usuario"

    def __str__(self) -> str:
        return f"Perfil de {self.user.username}"

