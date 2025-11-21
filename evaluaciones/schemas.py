from drf_spectacular.utils import extend_schema, OpenApiExample

def schema_eval_publish(fn):
    return extend_schema(
        summary="Publicar evaluación",
        description="Permite publicar una evaluación para que sea visible por los estudiantes.",
        responses={
            200: OpenApiExample(
                "Éxito",
                value={"status": "published", "id": 1},
                response_only=True,
            )
        },
    )(fn)


def schema_eval_unpublish(fn):
    return extend_schema(
        summary="Ocultar evaluación",
        description="Permite ocultar una evaluación para que no sea visible por los estudiantes.",
        responses={
            200: OpenApiExample(
                "Éxito",
                value={"status": "unpublished", "id": 1},
                response_only=True,
            )
        },
    )(fn)


# Para la acción "lock"
def schema_eval_lock(fn):
    return extend_schema(
        summary="Bloquear evaluación",
        description="Bloquea la evaluación para evitar modificaciones.",
        responses={
            200: OpenApiExample(
                "Éxito",
                value={"status": "locked", "id": 1},
                response_only=True,
            )
        },
    )(fn)


def schema_eval_unlock(fn):
    return extend_schema(
        summary="Desbloquear evaluación",
        description="Desbloquea la evaluación para permitir modificaciones.",
        responses={
            200: OpenApiExample(
                "Éxito",
                value={"status": "unlocked", "id": 1},
                response_only=True,
            )
        },
    )(fn)


def schema_eval_recompute_avg(fn):
    return extend_schema(
        summary="Recalcular promedio",
        description="Recalcula el promedio de la evaluación, actualizando la cache de promedio.",
        responses={
            200: OpenApiExample(
                "Recalculado",
                value={"status": "recomputed", "avg_cache": "6.5"},
                response_only=True,
            )
        },
    )(fn)


def schema_eval_export_all(fn):
    return extend_schema(
        summary="Exportar todas las evaluaciones",
        description="Exporta todas las evaluaciones de un curso-asignatura a CSV.",
        responses={
            200: OpenApiExample(
                "Archivo CSV",
                value={"status": "exported", "file": "/path/to/file.csv"},
                response_only=True,
            )
        },
    )(fn)


def schema_grades_bulk_upsert(fn):
    return extend_schema(
        summary="Cargar/actualizar notas en lote",
        description="Permite cargar o actualizar notas en lote para una evaluación específica.",
        responses={
            200: OpenApiExample(
                "Notas Cargadas",
                value={"status": "success", "ok_ids": [1, 2, 3], "errors": []},
                response_only=True,
            ),
            400: OpenApiExample(
                "Errores",
                value={"status": "error", "errors": [{"index": 0, "errors": "Invalid grade"}]},
                response_only=True,
            ),
        },
    )(fn)


def schema_closure_close(fn):
    return extend_schema(
        summary="Cerrar periodo",
        description="Cierra un periodo para que no se puedan realizar más cambios en las evaluaciones.",
        responses={
            200: OpenApiExample(
                "Cerrado",
                value={"status": "closed", "weights_sum_snapshot": "95.0", "weights_exact_100": True},
                response_only=True,
            )
        },
    )(fn)


def schema_closure_reopen(fn):
    return extend_schema(
        summary="Reabrir periodo",
        description="Reabre un periodo que fue cerrado para permitir modificaciones.",
        responses={
            200: OpenApiExample(
                "Reabierto",
                value={"status": "reopened"},
                response_only=True,
            )
        },
    )(fn)
