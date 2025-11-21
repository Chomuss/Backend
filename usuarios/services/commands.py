from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Iterable, Tuple

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import transaction
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from ..models.domain import Profile
from ..models.choices import AccountStatus, StaffArea
from ..services.validators import (
    PasswordPolicy,
    clean_spaces,
    normalize_account_status_is_active,
    normalize_phone,
    normalize_rut,
    smart_title,
    validate_email,
    validate_language,
    validate_password_strength,
    validate_phone,
    validate_primary_role_flags,
    validate_rut,
    validate_timezone,
    validate_username,
)
from .. import policies as pol

from typing import TYPE_CHECKING, Type, cast

if TYPE_CHECKING:
    # Import solo para tipado (evita ciclos al iniciar Django)
    from ..models.domain import User as UserModel

User: "Type[UserModel]" = cast("Type[UserModel]", get_user_model())


# =========================
# Tipos y helpers de contexto
# =========================
@dataclass(frozen=True)
class RequestContext:
    actor_id: Optional[int] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None


@dataclass(frozen=True)
class InviteResult:
    user_id: int
    email: str
    uidb64: str
    token: str


@dataclass(frozen=True)
class PasswordResetResult:
    user_id: int
    uidb64: str
    token: str


def _ensure_groups(groups: Iterable[str]) -> list[Group]:
    out: list[Group] = []
    for name in groups:
        g, _ = Group.objects.get_or_create(name=name)
        out.append(g)
    return out


def _desired_groups_for_user(u: UserModel) -> set[str]:
    """
    Calcula grupos recomendados a partir de flags primarios y área.
    No elimina otros grupos manuales por defecto (ver sync_groups strict).
    """
    desired: set[str] = set()

    if u.is_teacher:
        desired.add(pol.ROLE_DOCENTE)
    if u.is_guardian:
        desired.add(pol.ROLE_APODERADO)
    if u.is_staff_aux:
        desired.add(pol.ROLE_AUXILIAR)

    area_map = {
        StaffArea.UTP: pol.ROLE_UTP,
        StaffArea.DIRECCION: pol.ROLE_DIRECCION,
        StaffArea.CONVIVENCIA: pol.ROLE_CONVIVENCIA,
        StaffArea.ORIENTACION: pol.ROLE_ORIENTACION,
        StaffArea.BODEGA: pol.ROLE_BODEGA,
        StaffArea.TI: pol.ROLE_TI,
        StaffArea.ADMIN: pol.ROLE_DIRECCION, 
        StaffArea.NONE: None,
    }
    role_from_area = area_map.get(u.staff_area)
    if role_from_area:
        desired.add(role_from_area)

    return desired


def _sync_groups(u: UserModel, *, strict: bool = False) -> Tuple[int, int]:
    """
    Sincroniza grupos calculados con los del usuario.
    - strict=False: agrega los necesarios, no borra extras.
    - strict=True: deja exactamente los calculados (peligroso en producción si hay manuales).
    Retorna (agregados, removidos)
    """
    desired = _desired_groups_for_user(u)
    desired_groups = _ensure_groups(desired)

    current_names = set(u.groups.values_list("name", flat=True))
    desired_names = {g.name for g in desired_groups}

    added = 0
    removed = 0

    to_add = desired_names - current_names
    if to_add:
        u.groups.add(*Group.objects.filter(name__in=to_add))
        added = len(to_add)

    if strict:
        to_remove = current_names - desired_names
        if to_remove:
            u.groups.remove(*Group.objects.filter(name__in=to_remove))
            removed = len(to_remove)

    return added, removed


def _check_unique_email(email: Optional[str], *, exclude_id: Optional[int] = None) -> None:
    if not email:
        return
    qs = User.objects.filter(email__iexact=email)
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    if qs.exists():
        raise ValidationError("Ya existe un usuario con ese email.")


# =========================
# Comandos
# =========================
@transaction.atomic
def create_user(
    *,
    username: str,
    password: Optional[str] = None,
    email: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    rut: Optional[str] = None,
    phone: Optional[str] = None,
    alt_phone: Optional[str] = None,
    language: Optional[str] = "es-cl",
    timezone_str: Optional[str] = "America/Santiago",
    is_teacher: bool = False,
    is_guardian: bool = False,
    is_staff_aux: bool = False,
    staff_area: str = StaffArea.NONE,
    account_status: str = AccountStatus.ACTIVE,
    must_change_password: bool = False,
    is_verified: bool = False,
    password_policy: PasswordPolicy = PasswordPolicy(),
    ctx: Optional[RequestContext] = None,
) -> UserModel:
    """
    Crea un usuario aplicando validaciones de dominio y normalizaciones.
    - Si no se pasa password: se crea con contraseña inutilizable e `must_change_password=True`.
    - Alinea is_active con account_status.
    - Sincroniza grupos recomendados a partir de flags/área.
    """
    username = validate_username(username)
    email = validate_email(email)
    _check_unique_email(email)
    first_name = smart_title(clean_spaces(first_name or "")) if first_name else ""
    last_name = smart_title(clean_spaces(last_name or "")) if last_name else ""
    rut = validate_rut(normalize_rut(rut))
    phone = validate_phone(normalize_phone(phone))
    alt_phone = validate_phone(normalize_phone(alt_phone))
    language = validate_language(language)
    timezone_str = validate_timezone(timezone_str)

    validate_primary_role_flags(
        is_teacher=is_teacher, is_guardian=is_guardian, is_staff_aux=is_staff_aux
    )

    account_status, is_active = normalize_account_status_is_active(
        account_status=account_status, is_active=True
    )

    u = User(
        username=username,
        email=email or "",
        first_name=first_name,
        last_name=last_name,
        rut=rut or "",
        phone=phone or "",
        alt_phone=alt_phone or "",
        language=language or "es-cl",
        timezone=timezone_str or "America/Santiago",
        is_teacher=is_teacher,
        is_guardian=is_guardian,
        is_staff_aux=is_staff_aux,
        staff_area=staff_area,
        account_status=account_status,
        must_change_password=must_change_password or (password is None),
        is_verified=is_verified,
        is_active=is_active,
    )

    if password:
        validate_password_strength(password, policy=password_policy, context={"username": username, "email": email or ""})
        u.set_password(password)
    else:
        u.set_unusable_password()

    u.full_clean()
    u.save()

    Profile.objects.get_or_create(user=u)

    _sync_groups(u, strict=False)

    return u


@transaction.atomic
def update_user_basic(
    user_id: int,
    *,
    email: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    rut: Optional[str] = None,
    phone: Optional[str] = None,
    alt_phone: Optional[str] = None,
    language: Optional[str] = None,
    timezone_str: Optional[str] = None,
    ctx: Optional[RequestContext] = None,
) -> UserModel:
    """Actualiza datos básicos, con normalización y validación amable."""
    try:
        u: UserModel = User.objects.select_for_update().get(pk=user_id)
    except ObjectDoesNotExist:
        raise ValidationError("Usuario no encontrado.")

    if email is not None:
        email = validate_email(email)
        _check_unique_email(email, exclude_id=u.pk)
        u.email = email or ""

    if first_name is not None:
        u.first_name = smart_title(clean_spaces(first_name))
    if last_name is not None:
        u.last_name = smart_title(clean_spaces(last_name))
    if rut is not None:
        u.rut = validate_rut(normalize_rut(rut)) or ""
    if phone is not None:
        u.phone = validate_phone(normalize_phone(phone)) or ""
    if alt_phone is not None:
        u.alt_phone = validate_phone(normalize_phone(alt_phone)) or ""
    if language is not None:
        u.language = validate_language(language) or u.language
    if timezone_str is not None:
        u.timezone = validate_timezone(timezone_str) or u.timezone

    u.full_clean()
    u.save(update_fields=[
        "email","first_name","last_name","rut","phone","alt_phone","language","timezone","updated_at" if hasattr(u, "updated_at") else "date_joined"  # harmless
    ])

    return u


@transaction.atomic
def set_roles(
    user_id: int,
    *,
    is_teacher: Optional[bool] = None,
    is_guardian: Optional[bool] = None,
    is_staff_aux: Optional[bool] = None,
    staff_area: Optional[str] = None,
    strict_groups: bool = False,
    ctx: Optional[RequestContext] = None,
) -> UserModel:
    """Actualiza flags de rol primario y área; sincroniza grupos."""
    try:
        u: UserModel = User.objects.select_for_update().get(pk=user_id)
    except ObjectDoesNotExist:
        raise ValidationError("Usuario no encontrado.")

    new_teacher = u.is_teacher if is_teacher is None else bool(is_teacher)
    new_guardian = u.is_guardian if is_guardian is None else bool(is_guardian)
    new_aux = u.is_staff_aux if is_staff_aux is None else bool(is_staff_aux)

    validate_primary_role_flags(
        is_teacher=new_teacher, is_guardian=new_guardian, is_staff_aux=new_aux
    )

    u.is_teacher = new_teacher
    u.is_guardian = new_guardian
    u.is_staff_aux = new_aux

    if staff_area is not None:
        u.staff_area = staff_area

    u.full_clean()
    u.save(update_fields=["is_teacher", "is_guardian", "is_staff_aux", "staff_area"])

    _sync_groups(u, strict=strict_groups)
    return u


@transaction.atomic
def change_account_status(
    user_id: int,
    *,
    new_status: str,
    ctx: Optional[RequestContext] = None,
) -> UserModel:
    """Cambia estado de cuenta y alinea is_active."""
    if new_status not in AccountStatus.values:
        raise ValidationError("Estado de cuenta inválido.")

    try:
        u: UserModel = User.objects.select_for_update().get(pk=user_id)
    except ObjectDoesNotExist:
        raise ValidationError("Usuario no encontrado.")

    status, active = normalize_account_status_is_active(account_status=new_status, is_active=u.is_active)
    u.account_status = status
    u.is_active = active
    u.full_clean()
    u.save(update_fields=["account_status", "is_active"])

    return u


@transaction.atomic
def set_password(
    user_id: int,
    *,
    new_password: str,
    policy: PasswordPolicy = PasswordPolicy(),
    ctx: Optional[RequestContext] = None,
    clear_must_change: bool = True,
) -> None:
    """Setea contraseña validando política; opcionalmente limpia 'must_change_password'."""
    try:
        u: UserModel = User.objects.select_for_update().get(pk=user_id)
    except ObjectDoesNotExist:
        raise ValidationError("Usuario no encontrado.")

    validate_password_strength(new_password, policy=policy, context={"username": u.username, "email": u.email})
    u.set_password(new_password)
    if clear_must_change:
        u.must_change_password = False
    u.save(update_fields=["password", "must_change_password"])



@transaction.atomic
def force_password_reset(user_id: int, *, ctx: Optional[RequestContext] = None) -> PasswordResetResult:
    """Marca 'must_change_password' y emite token de reseteo."""
    try:
        u: UserModel = User.objects.select_for_update().get(pk=user_id)
    except ObjectDoesNotExist:
        raise ValidationError("Usuario no encontrado.")

    u.must_change_password = True
    u.save(update_fields=["must_change_password"])

    uidb64 = urlsafe_base64_encode(force_bytes(u.pk))
    token = default_token_generator.make_token(u)


    return PasswordResetResult(user_id=u.pk, uidb64=uidb64, token=token)


@transaction.atomic
def invite_user(
    *,
    email: str,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    username: Optional[str] = None,
    staff_area: str = StaffArea.NONE,
    ctx: Optional[RequestContext] = None,
) -> InviteResult:
    """
    Crea (o re-invita) un usuario con estado INVITED.
    - Si existe un usuario con ese email:
        - Si está INVITED → reemite token.
        - Si está DEACTIVATED → lo pasa a INVITED.
        - Si está ACTIVO/SUSP/LOCKED → error.
    - Genera token de invitación (uidb64 + token).
    """
    email = validate_email(email)
    if not email:
        raise ValidationError("Email obligatorio para invitación.")

    existing: Optional[UserModel] = User.objects.filter(email__iexact=email).first()

    if existing:
        u = existing
        if u.account_status in (AccountStatus.ACTIVE, AccountStatus.SUSPENDED, AccountStatus.LOCKED):
            raise ValidationError("Ya existe un usuario con ese email; no se puede invitar.")
        u.account_status = AccountStatus.INVITED
        u.is_active = True
        u.must_change_password = True
        if first_name is not None:
            u.first_name = smart_title(clean_spaces(first_name))
        if last_name is not None:
            u.last_name = smart_title(clean_spaces(last_name))
        u.staff_area = staff_area or u.staff_area
        u.set_unusable_password()
        u.full_clean()
        u.save()
        _sync_groups(u, strict=False)
    else:
        # Crear nuevo
        if not username:
            base = email.split("@", 1)[0].replace("+", ".").replace(" ", ".")
            candidate = base
            i = 1
            while User.objects.filter(username__iexact=candidate).exists():
                i += 1
                candidate = f"{base}.{i}"
            username = candidate

        username = validate_username(username)
        _check_unique_email(email)

        u = User(
            username=username,
            email=email,
            first_name=smart_title(clean_spaces(first_name or "")),
            last_name=smart_title(clean_spaces(last_name or "")),
            staff_area=staff_area,
            account_status=AccountStatus.INVITED,
            is_active=True,
            must_change_password=True,
            is_verified=False,
        )
        u.set_unusable_password()
        u.full_clean()
        u.save()
        Profile.objects.get_or_create(user=u)
        _sync_groups(u, strict=False)

    uidb64 = urlsafe_base64_encode(force_bytes(u.pk))
    token = default_token_generator.make_token(u)
    return InviteResult(user_id=u.pk, email=u.email, uidb64=uidb64, token=token)


@transaction.atomic
def verify_email(user_id: int, *, ctx: Optional[RequestContext] = None) -> None:
    try:
        u: UserModel = User.objects.select_for_update().get(pk=user_id)
    except ObjectDoesNotExist:
        raise ValidationError("Usuario no encontrado.")
    u.is_verified = True
    u.save(update_fields=["is_verified"])


@transaction.atomic
def update_profile(
    user_id: int,
    *,
    address: Optional[str] = None,
    emergency_contact: Optional[str] = None,
    birth_city: Optional[str] = None,
    notes: Optional[str] = None,
    ctx: Optional[RequestContext] = None,
) -> Profile:
    """Actualiza/crea perfil asociado al usuario."""
    try:
        u: UserModel = User.objects.only("id").get(pk=user_id)
    except ObjectDoesNotExist:
        raise ValidationError("Usuario no encontrado.")

    p, _ = Profile.objects.select_for_update().get_or_create(user=u)
    if address is not None:
        p.address = clean_spaces(address)
    if emergency_contact is not None:
        p.emergency_contact = clean_spaces(emergency_contact)
    if birth_city is not None:
        p.birth_city = smart_title(clean_spaces(birth_city))
    if notes is not None:
        p.notes = clean_spaces(notes)

    p.save()
    return p
