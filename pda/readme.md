1) Resumen funcional

La app pda administra el ciclo de vida de los dispositivos PDA dentro de una organización: su registro, asignación, mantenimiento, conexión con sistemas, y eliminación.
Opera como un sistema de inventario, control y trazabilidad de equipos, permitiendo gestionar:

Dispositivos registrados (Device) con información de hardware, sistema, versión, estado y responsable.

Asignaciones y vínculos con usuarios, zonas o sucursales.

Sincronización y carga de configuraciones mediante importaciones y “feeds” (archivos automáticos).

Exportación e importación masiva de datos con control de validación (export_devices.py, import_shortcuts.py).

Mantenimiento automatizado: limpieza de registros antiguos o inactivos (purge_devices.py) y reconstrucción de feeds (rebuild_feed.py).

API REST completa para integrar con otros sistemas, incluyendo filtros, permisos y rate-limiting.

Auditoría y políticas de acceso configuradas en policies.py.

En conjunto, la app actúa como módulo de administración de hardware móvil, garantizando que cada PDA esté correctamente configurado, asignado y sincronizado, con mecanismos automáticos para limpieza y control de consistencia.
