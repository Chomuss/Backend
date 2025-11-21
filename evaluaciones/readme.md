1) Resumen funcional

Administra el ciclo completo de evaluaciones académicas por Curso–Asignatura y Período:

Define evaluaciones con fecha, título y ponderación (%).

Registra notas por estudiante, con estados (vigente/anulada) y comentarios.

Mantiene un promedio de evaluación (cache) y calcula el promedio acumulado por curso del estudiante.

Controla publicación (visible o no a estudiantes/familias) y bloqueo (evita ediciones).

Permite cierre de período por Curso–Asignatura (con snapshot de suma de ponderaciones), con reapertura controlada.

Ofrece API REST para CRUD, operaciones masivas (bulk upsert de notas), exportaciones CSV/Excel y reportes.

Incluye tareas Celery de mantenimiento (recalcular promedios, normalizar ponderaciones) y alertas (detectar sobre-ponderación, outliers).

Provee Django Admin pensado para la operación diaria (filtros, badges de promedio, exportaciones).
