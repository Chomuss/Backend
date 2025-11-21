1) Resumen funcional

La app matriculas gestiona el ciclo de vida de la matrícula de estudiantes en cursos: alta (enroll), movimientos (traslados), finalización (retiro), y masivos (matriculación/baja por curso o por período).
Incluye:

Catálogo de motivos de retiro (WithdrawalReason).

Matrículas (Enrollment) con estado activo/terminado y fechas de inicio/fin.

Movimientos de matrícula (EnrollmentMovement) que auditan cada acción: ALTA, TRASLADO (OUT/IN), FIN.

Reglas de negocio robustas: una matrícula activa por estudiante, validación de fechas, coherencia de períodos.

Servicios transaccionales (commands/queries/validators) para operaciones atómicas y masivas.

API REST completa (DRF) con acciones dedicadas: finalizar, cierre por período, import/export.

Django Admin con acciones masivas y exportación CSV.
