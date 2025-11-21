1) Resumen funcional

La app mensajeria gestiona contactos, plantillas y mensajes salientes (Outbox) con soporte de campañas masivas, adjuntos y registro de mensajes entrantes (Inbox). Provee:

CRUD de Contact y MessageTemplate por canal (EMAIL / SMS / WHATSAPP, etc.) y locale.

OutboxMessage para programar/enviar mensajes individuales (asociables a campaña, contacto o destinatario directo).

BroadcastCampaign para planificar envíos masivos con filtros y estados (DRAFT, SCHEDULED, RUNNING, COMPLETED…).

MessageAttachment para adjuntos (e-mail).

InboxMessage para registrar respuestas/entradas.

API REST completa para contactos, plantillas, campañas y outbox; vistas admin con exportaciones CSV y acciones rápidas.
