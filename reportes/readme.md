1) Resumen funcional

La app reportes centraliza la creación, almacenamiento, categorización y distribución de reportes dentro del sistema.
Su objetivo es proporcionar un módulo genérico para definir informes (en PDF, Excel, JSON o HTML), parametrizarlos y consultarlos mediante una API REST.

Principales capacidades:

Definición y metadatos de reportes (modelo Report), con nombre, tipo, formato, categoría y descripción.

Ejecuciones de reportes (ReportRun), que almacenan resultados, estado, duración y usuario solicitante.

Parámetros dinámicos (ReportParam) asociados a cada tipo de reporte.

Gestión de acceso y permisos mediante permissions.py y choices.py.

API REST con filtros, paginación y permisos para listar, ejecutar o consultar reportes previos.

Admin y validaciones para control interno y auditoría.

En resumen, reportes actúa como el núcleo de la generación y trazabilidad de informes del sistema, integrando datos de múltiples módulos (observaciones, PDA, etc.) para proveer métricas y resultados exportables.
