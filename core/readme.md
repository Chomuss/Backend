1) Resumen funcional

core centraliza configuración y operaciones transversales del sistema:

Feature flags con rollout porcentual por entorno y condiciones (audiencias).

System settings tipados, con valores secretos y control de visibilidad.

Banners/mensajes globales por nivel (INFO/WARN/ERROR), ventana de tiempo y audiencia.

Ventanas de mantención por scope (GLOBAL/APP/x), con validaciones de tiempo y cancelación.

Locks distribuidos simples (row-based) para exclusión mutua por nombre + TTL.

API tokens internos con hash del token (nunca almacena el secreto en claro), last4, expiración y trazabilidad de uso.

API REST completa para todo lo anterior y un healthcheck con chequeos de flags, settings y ventanas activas.

Admin con acciones, badges y filtros listos para operación.
