from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from django.views.generic import RedirectView

from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView, TokenVerifyView


def api_index(_request):
    return JsonResponse(
        {
            "usuarios": "/api/usuarios/",
            "academico": "/api/academico/",
            "horarios": "/api/horarios/",
            "asistencia": "/api/asistencia/",
            "evaluaciones": "/api/evaluaciones/",
            "mensajeria": "/api/mensajeria/",
            "notificaciones": "/api/notificaciones/",
            "salas": "/api/salas/",
            "inventario": "/api/inventario/",
            "observaciones": "/api/observaciones/",
            "pda": "/api/pda/",
            "auth_browsable_api": "/api/auth/",
            "schema": "/api/schema/",
            "swagger": "/api/schema/swagger/",
            "redoc": "/api/schema/redoc/",
            "healthcheck": "/health/",
        }
    )


def healthcheck(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(url="/api/", permanent=False)),
    path("api/", api_index),

    # Apps
    path("api/usuarios/", include("usuarios.api.urls")),
    path("api/academico/", include("academico.api.urls")),
    path("api/horarios/", include("horarios.api.urls")),
    path("api/asistencia/", include("asistencia.api.urls")),
    path("api/evaluaciones/", include("evaluaciones.api.urls")),
    path("api/mensajeria/", include("mensajeria.api.urls")),
    path("api/notificaciones/", include("notificaciones.api.urls")),
    path("api/salas/", include("salas.api.urls")),
    path("api/inventario/", include("inventario.api.urls")),
    path("api/observaciones/", include("observaciones.api.urls")),
    path("api/pda/", include("pda.api.urls")),
    path("api/auditoria/", include("auditoria.api.urls")),
    path("api/biblioteca/", include("biblioteca.api.urls")),
    path("api/core/", include("core.api.urls")),
    path("api/documentos/", include("documentos.api.urls")),
    path("api/matriculas/", include("matriculas.api.urls")),
    path("api/reportes/", include("reportes.api.urls")),

    # JWT
    path("api/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/token/verify/", TokenVerifyView.as_view(), name="token_verify"),

    # OpenAPI
    path("api/schema/", SpectacularAPIView.as_view(api_version="v1"), name="schema"),
    path("api/schema/swagger/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/schema/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
