1) Resumen funcional

Gestiona la planificación horaria de clases por Período y Curso–Asignatura:

Define salas (capacidad/estado) y bloques horarios (código, hora inicio/fin, minutos).

Crea entradas de horario (día de semana, bloque, sala, docente, curso–asignatura).

Registra excepciones puntuales por fecha: CANCEL, MOVE (mover a otro bloque), ROOM (cambiar sala), SUBSTITUTE (docente reemplazo).

Detecta conflictos (choque de sala/docente/bloque) y ofrece exportaciones CSV/JSON.

Provee API REST completa y Django Admin operativo.

Incluye tareas Celery: auto-asignación de salas disponibles, sincronizar docentes desde asignaciones, generación de planillas diarias por docente/curso.

Se integra con académico (Períodos, Curso–Asignatura, Docentes) y habilita insumos para asistencia (registro por bloque real o efectivo).
