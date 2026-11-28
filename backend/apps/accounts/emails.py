"""Изпращане на имейли от приложението accounts."""
import logging

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlencode, urlsafe_base64_encode
from django.utils.translation import gettext as _

logger = logging.getLogger(__name__)


def build_password_reset_url(user) -> str:
    """Линк към страницата за нова парола във frontend (Next.js)."""
    query = urlencode(
        {
            "uid": urlsafe_base64_encode(force_bytes(user.pk)),
            "token": default_token_generator.make_token(user),
        }
    )
    return f"{settings.FRONTEND_URL.rstrip('/')}{settings.PASSWORD_RESET_FRONTEND_PATH}?{query}"


def send_password_reset_email(user) -> None:
    """
    Изпраща писмо с линк за възстановяване на паролата.

    Грешка при изпращане само се логва: отговорът на API трябва да е един и
    същ, независимо дали имейлът съществува и дали писмото е тръгнало.
    """
    context = {
        "user": user,
        "reset_url": build_password_reset_url(user),
        "timeout_minutes": settings.PASSWORD_RESET_TIMEOUT // 60,
    }
    subject = _("Password reset for GrowthBuddy AI")
    body = render_to_string("accounts/password_reset_email.txt", context)
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email])
    except Exception:  # noqa: BLE001 — SMTP може да хвърли различни грешки
        logger.exception("Неуспешно изпращане на писмо за нова парола (user_id=%s)", user.pk)
