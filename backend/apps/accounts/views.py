"""
Auth API: сесии на Django + CSRF защита.

Frontend (Next.js) работи така:
1. GET /api/auth/csrf/ — получава CSRF cookie и csrfToken в отговора.
2. Всяка POST/PATCH/DELETE заявка изпраща хедър X-CSRFToken и cookie-тата
   (fetch с credentials: "include").
3. След вход/регистрация/изход Django сменя CSRF токена — frontend трябва
   отново да извика /api/auth/csrf/.
"""
from django.contrib.auth import login, logout, update_session_auth_hash
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.emails import send_password_reset_email
from apps.accounts.serializers import (
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserSerializer,
)
from apps.accounts.throttles import IPScopedRateThrottle


class CsrfProtectedMixin:
    """
    Задължителна CSRF проверка и за анонимни заявки.

    SessionAuthentication на DRF проверява CSRF само за вече влезли
    потребители. Публичните POST endpoint-и (вход, регистрация, парола)
    я изискват винаги — защита от login CSRF. При грешка DRF връща 403 JSON.
    """

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method not in ("GET", "HEAD", "OPTIONS", "TRACE"):
            SessionAuthentication().enforce_csrf(request)


class PublicAuthView(CsrfProtectedMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [IPScopedRateThrottle]


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfTokenView(APIView):
    """GET /api/auth/csrf/ — задава CSRF cookie и връща токена."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        # Токенът е и в тялото: ако frontend е на друг поддомейн, JS не може
        # да прочете cookie-то на API, но може да изпрати токена в хедъра.
        return Response({"csrfToken": get_token(request)})


class RegisterView(PublicAuthView):
    """POST /api/auth/register/ — създава профил и влиза в него."""

    throttle_scope = "register"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(PublicAuthView):
    """POST /api/auth/login/ — вход с имейл и парола."""

    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        # login() създава нов session key (защита от session fixation)
        # и сменя CSRF токена.
        login(request, user)
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    """POST /api/auth/logout/ — изтрива сесията. Изисква вход."""

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/auth/me/ — профил на текущия потребител."""

    serializer_class = UserSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


class PasswordChangeView(APIView):
    """POST /api/auth/password/change/ — смяна на парола от влязъл потребител."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_change"

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        # Текущата сесия остава активна, другите сесии на потребителя се
        # прекратяват (хешът на паролата е част от сесията).
        update_session_auth_hash(request, user)
        return Response({"detail": _("Your password has been changed.")})


class PasswordResetRequestView(PublicAuthView):
    """
    POST /api/auth/password/reset/ — заявка за линк за нова парола.

    Отговорът е винаги един и същ (200), за да не се разкрива дали имейлът
    е регистриран.
    """

    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.get_user()
        if user is not None:
            send_password_reset_email(user)
        return Response(
            {
                "detail": _(
                    "If an account with this email exists, we have sent "
                    "instructions for resetting the password."
                )
            }
        )


class PasswordResetConfirmView(PublicAuthView):
    """POST /api/auth/password/reset/confirm/ — нова парола по линк от писмото."""

    throttle_scope = "password_reset_confirm"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        # Не влизаме автоматично: потребителят влиза с новата парола.
        # Старите сесии стават невалидни, защото хешът на паролата се смени.
        return Response({"detail": _("Your password has been reset. You can now log in.")})
