1) Resumen funcional

La app notificaciones orquesta la entrega de notificaciones multicanal (EMAIL, SMS, PUSH, WEBHOOK) mediante:

Plantillas (NotificationTemplate) con subject/body, locale, versiones y defaults.

Tópicos de suscripción (NotificationTopic) y opt-in/opt-out por canal (Subscription).

Endpoints/Proveedores configurables por canal (ChannelEndpoint), con cuotas y rate limits.

Notificaciones encoladas (Notification) con prioridad, agenda, contexto/metadata, referencia genérica a entidad de negocio (GenericFK).

Intentos de entrega (DeliveryAttempt) que registran cada intento (OK/FAIL), provider id, códigos, duración.

Adjuntos asociados a notificaciones (NotificationAttachment).

API REST para administrar plantillas, tópicos, suscripciones, endpoints, notificaciones e intentos.

Admin con listas, filtros, badges, y vistas de auditoría.

Tareas: procesamiento por lotes, reintentos y “requeue” de stuck.
