1) Resumen funcional

La app salas administra el inventario y uso de salas de reuniones, laboratorios, aulas o espacios compartidos.
Permite registrar salas con sus características, controlar su disponibilidad, manejar reservas y calcular niveles de ocupación o uso.

Funciones principales:

Gestión de salas (Room): nombre, capacidad, tipo, ubicación, equipamiento.

Reservas (Booking): manejo de solicitudes, aprobaciones, horarios y conflictos.

Control de ocupación (Occupancy): registro histórico de uso y cálculo de métricas.

Importación y exportación masiva (import_rooms.py, export_bookings.py).

Cálculo automático de ocupación (rebuild_occupancy.py).

API REST completa para operaciones CRUD, filtrado por disponibilidad y reportes de uso.

Servicios (commands y queries) que encapsulan la lógica de negocio.

Integración con políticas de acceso (policies.py) y validadores para evitar solapamientos.

En conjunto, salas ofrece un módulo sólido para administración y seguimiento del uso de espacios, con automatización, auditoría y análisis de ocupación.
