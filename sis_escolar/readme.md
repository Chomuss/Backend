1) Resumen funcional

El proyecto sis_escolar constituye el núcleo central (Core) del sistema escolar desarrollado en Django.
Es responsable de configurar la infraestructura, la integración entre las distintas aplicaciones (académico, observaciones, pda, salas, reportes, etc.) y los servicios globales del sistema.

Principales funciones:

Configuración central de Django y DRF, incluyendo bases de datos, middleware, apps instaladas y rutas.

Integración de Celery para tareas asíncronas (notificaciones, importaciones, cálculos, etc.).

Gestión de URLs globales, enlazando todas las aplicaciones del ecosistema.

Configuración de seguridad, almacenamiento, CORS y autenticación.

Módulo de despliegue WSGI/ASGI, permitiendo ejecución en entornos productivos o de desarrollo.

Ejecución de tareas programadas (background tasks) mediante Celery y worker Redis o RabbitMQ.

En conjunto, sis_escolar funciona como el “orquestador” del ecosistema de aplicaciones, asegurando coherencia, comunicación y operación conjunta.
