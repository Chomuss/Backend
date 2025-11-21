from __future__ import annotations

import re
from dataclasses import dataclass

from ..models.domain import AppClient, compare_semver
from ..models.constraints import PLATFORMS, PREF_SCOPES


@dataclass
class ValidationResult:
    ok: bool
    detail: str = ""
    data: object | None = None


# -----------------------------
# Helpers de validación
# -----------------------------
def validate_platform(platform: str) -> ValidationResult:
    if platform not in PLATFORMS:
        return ValidationResult(False, f"Plataforma inválida: {platform}.")
    return ValidationResult(True)


_PREF_KEY_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


def validate_pref_key(key: str) -> ValidationResult:
    if not key or not _PREF_KEY_RE.match(key):
        return ValidationResult(False, "Clave de preferencia inválida (1..80, A-Za-z0-9_.:-).")
    return ValidationResult(True)


def validate_pref_scope(scope: str) -> ValidationResult:
    if scope not in PREF_SCOPES:
        return ValidationResult(False, f"Scope inválido: {scope}.")
    return ValidationResult(True)


def validate_push_token(token: str | None) -> ValidationResult:
    if token is None or token == "":
        return ValidationResult(True)
    if len(token) < 10 or len(token) > 350:
        return ValidationResult(False, "push_token con longitud inválida.")
    if not re.fullmatch(r"^[A-Za-z0-9_\-:.=+/|]+$", token):
        return ValidationResult(False, "push_token contiene caracteres inválidos.")
    return ValidationResult(True)


def validate_device_uid(uid: str) -> ValidationResult:
    if not uid or len(uid) < 6 or len(uid) > 140:
        return ValidationResult(False, "device_uid inválido.")
    return ValidationResult(True)


def validate_version_string(ver: str | None) -> ValidationResult:
    if ver is None or ver == "":
        return ValidationResult(True)
    if not re.fullmatch(r"^\d+(\.\d+){0,2}$", ver):
        return ValidationResult(False, "Versión inválida. Use semver corto p.ej. 1.2.3")
    return ValidationResult(True)


def validate_min_supported_version(
    *, platform: str, package_id: str, client_version: str | None
) -> ValidationResult:
    """
    Verifica si la versión del cliente está por debajo de la mínima soportada.
    Retorna en data: {"requires_update": bool, "current_version": str, "min_supported_version": str, "force_update": bool, "release_notes": str}
    """
    qplat = validate_platform(platform)
    if not qplat.ok:
        return qplat

    app = (
        AppClient.objects.filter(platform=platform, package_id=package_id, is_deleted=False)
        .order_by("-updated_at", "-id")
        .first()
    )
    if not app:
        return ValidationResult(True, data={"requires_update": False, "current_version": "", "min_supported_version": "", "force_update": False, "release_notes": ""})

    if not client_version:
        return ValidationResult(
            True,
            data={
                "requires_update": False,
                "current_version": app.current_version,
                "min_supported_version": app.min_supported_version,
                "force_update": app.force_update,
                "release_notes": app.release_notes,
            },
        )

    comp = compare_semver(client_version, app.min_supported_version)
    needs = comp < 0
    return ValidationResult(
        True,
        data={
            "requires_update": needs or app.force_update,
            "current_version": app.current_version,
            "min_supported_version": app.min_supported_version,
            "force_update": app.force_update,
            "release_notes": app.release_notes,
        },
    )


def validate_device_payload(
    *,
    platform: str,
    device_uid: str,
    push_token: str | None = None,
    app_version: str | None = None,
) -> ValidationResult:
    vp = validate_platform(platform)
    if not vp.ok:
        return vp
    vu = validate_device_uid(device_uid)
    if not vu.ok:
        return vu
    vt = validate_push_token(push_token)
    if not vt.ok:
        return vt
    vv = validate_version_string(app_version)
    if not vv.ok:
        return vv
    return ValidationResult(True)
