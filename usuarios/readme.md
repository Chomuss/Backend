1) Resumen funcional

La app usuarios administra todo el ciclo de vida de los usuarios del sistema, incluyendo creación, autenticación, perfiles, roles y permisos específicos.
Es el módulo responsable de la identidad digital y control de acceso, integrando autenticación JWT, API REST y sincronización con otras apps del proyecto.

Principales capacidades:

Gestión de usuarios (User): creación, actualización, activación y bloqueo.

Roles y perfiles (Profile, Role): configuración granular de permisos.

Validaciones y políticas de seguridad (passwords, correos, unicidad, políticas de acceso).

Servicios (commands.py, queries.py, validators.py) para crear, autenticar y recuperar contraseñas.

API REST con endpoints de registro, login, actualización de perfil y gestión de roles.

Integración con las demás apps (observaciones, pda, salas, reportes) mediante referencias de usuario o permisos específicos.

En conjunto, la app usuarios proporciona la infraestructura de seguridad y control de acceso sobre la cual opera todo el sistema escolar.
