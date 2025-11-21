from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .viewsets import (
    UserViewSet,
    PublicUserViewSet,
    MeView,
    ChangePasswordView,
)

app_name = "usuarios_api"

router = DefaultRouter()
router.register(r"users", UserViewSet, basename="user")
router.register(r"public-users", PublicUserViewSet, basename="public-user")

urlpatterns = [
    path("", include(router.urls)),
    path("me/", MeView.as_view(), name="me"),
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
]
