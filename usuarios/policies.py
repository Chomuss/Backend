from __future__ import annotations
from typing import Final, Mapping, FrozenSet

"""
Políticas de autorización y alcance por rol.
Se consumen desde permisos DRF, seeds de grupos y sincronización guardian.
No aplica efectos laterales; solo constantes y tablas.
"""

# =========================
# Roles del sistema
# =========================
ROLE_SUPERADMIN: Final = "superadmin"
ROLE_DIRECCION: Final = "direccion"
ROLE_UTP: Final = "utp"
ROLE_DOCENTE: Final = "docente"
ROLE_CONVIVENCIA: Final = "convivencia"
ROLE_ORIENTACION: Final = "orientacion"
ROLE_BODEGA: Final = "bodega"
ROLE_TI: Final = "ti"
ROLE_APODERADO: Final = "apoderado"
ROLE_AUXILIAR: Final = "auxiliar"

ALL_ROLES: Final[FrozenSet[str]] = frozenset(
    {
        ROLE_SUPERADMIN,
        ROLE_DIRECCION,
        ROLE_UTP,
        ROLE_DOCENTE,
        ROLE_CONVIVENCIA,
        ROLE_ORIENTACION,
        ROLE_BODEGA,
        ROLE_TI,
        ROLE_APODERADO,
        ROLE_AUXILIAR,
    }
)

# =========================
# Scopes funcionales
# =========================
SCOPES: Final[FrozenSet[str]] = frozenset(
    {
        # identidad
        "users.view",
        "users.manage",
        "users.invite",
        # académico
        "academico.view",
        "academico.manage",
        # asistencia
        "asistencia.view",
        "asistencia.manage",
        # evaluaciones
        "evaluaciones.view",
        "evaluaciones.manage",
        # horarios
        "horarios.view",
        "horarios.manage",
        # observaciones / convivencia
        "observaciones.view",
        "observaciones.manage",
        # pda (apoyo)
        "pda.view",
        "pda.manage",
        # mensajería / notificaciones
        "mensajeria.view",
        "mensajeria.manage",
        "notificaciones.view",
        "notificaciones.manage",
        "notificaciones.send",
        # infraestructura
        "salas.view",
        "salas.manage",
        "inventario.view",
        "inventario.manage",
        # documentos
        "documentos.view",
        "documentos.manage",
        # reportes
        "reportes.view",
        "reportes.generate",
        # auditoría / integraciones
        "auditoria.view",
        "auditoria.manage",
        "integraciones.view",
        "integraciones.manage",
        # biblioteca / salud (si están activas)
        "biblioteca.view",
        "biblioteca.manage",
        "salud.view",
        "salud.manage",
    }
)

# =========================
# Matriz de scopes por rol
# =========================
ROLE_SCOPES: Final[Mapping[str, FrozenSet[str]]] = {
    ROLE_SUPERADMIN: SCOPES,
    ROLE_DIRECCION: frozenset(
        {
            "users.view",
            "users.manage",
            "academico.view",
            "academico.manage",
            "asistencia.view",
            "asistencia.manage",
            "evaluaciones.view",
            "evaluaciones.manage",
            "horarios.view",
            "horarios.manage",
            "observaciones.view",
            "observaciones.manage",
            "pda.view",
            "pda.manage",
            "notificaciones.view",
            "notificaciones.manage",
            "notificaciones.send",
            "salas.view",
            "salas.manage",
            "documentos.view",
            "documentos.manage",
            "reportes.view",
            "reportes.generate",
            "auditoria.view",
            "integraciones.view",
        }
    ),
    ROLE_UTP: frozenset(
        {
            "academico.view",
            "academico.manage",
            "asistencia.view",
            "asistencia.manage",
            "evaluaciones.view",
            "evaluaciones.manage",
            "horarios.view",
            "horarios.manage",
            "reportes.view",
            "reportes.generate",
            "notificaciones.view",
            "notificaciones.send",
            "documentos.view",
        }
    ),
    ROLE_DOCENTE: frozenset(
        {
            "academico.view",
            "asistencia.view",
            "asistencia.manage",      # marcar/justificar dentro de sus cursos
            "evaluaciones.view",
            "evaluaciones.manage",    # cargar/cerrar dentro de sus cursos
            "horarios.view",
            "observaciones.view",
            "observaciones.manage",   # crear observaciones de sus cursos
            "pda.view",
            "mensajeria.view",
            "mensajeria.manage",
            "documentos.view",
            "reportes.view",
        }
    ),
    ROLE_CONVIVENCIA: frozenset(
        {
            "observaciones.view",
            "observaciones.manage",
            "academico.view",
            "notificaciones.view",
            "notificaciones.manage",
            "notificaciones.send",
            "reportes.view",
        }
    ),
    ROLE_ORIENTACION: frozenset(
        {
            "pda.view",
            "pda.manage",
            "academico.view",
            "observaciones.view",
            "reportes.view",
        }
    ),
    ROLE_BODEGA: frozenset(
        {
            "inventario.view",
            "inventario.manage",
            "salas.view",
        }
    ),
    ROLE_TI: frozenset(
        {
            "users.view",
            "users.manage",
            "integraciones.view",
            "integraciones.manage",
            "auditoria.view",
            "reportes.view",
        }
    ),
    ROLE_APODERADO: frozenset(
        {
            # Alcance restringido a estudiantes asociados (object-level)
            "academico.view",
            "asistencia.view",
            "evaluaciones.view",
            "pda.view",
            "observaciones.view",
            "documentos.view",
            "mensajeria.view",
            "notificaciones.view",
        }
    ),
    ROLE_AUXILIAR: frozenset(
        {
            "salas.view",
            "inventario.view",
        }
    ),
}

# =========================
# Reglas de alcance por objeto
# =========================
OBJECT_SCOPE_RULES: Final[Mapping[str, str]] = {
    "academico.view": "same_school",
    "asistencia.view": "own_courses_or_students",
    "asistencia.manage": "own_courses",
    "evaluaciones.view": "same_school_or_own_courses",
    "evaluaciones.manage": "own_courses",
    "observaciones.view": "same_school_or_own_students",
    "observaciones.manage": "same_school",
    "pda.view": "same_school_or_own_students",
    "pda.manage": "same_school",
    "documentos.view": "same_school_or_own_students",
    "mensajeria.view": "same_school_or_own_user",
}

# =========================
# Grupos por defecto
# =========================
DEFAULT_GROUPS: Final[FrozenSet[str]] = frozenset(ALL_ROLES)

# =========================
# Utilidad: verificación de rol y scope
# =========================
def role_has_scope(role: str, scope: str) -> bool:
    """Consulta pura: indica si un rol posee un scope."""
    if role == ROLE_SUPERADMIN:
        return True
    scopes = ROLE_SCOPES.get(role, frozenset())
    return scope in scopes
