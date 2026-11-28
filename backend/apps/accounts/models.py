from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _


def normalize_email_address(email: str) -> str:
    """Имейлът се пази винаги в малки букви и без интервали в краищата."""
    return (email or "").strip().lower()


class UserManager(BaseUserManager):
    """Мениджър за потребители, които влизат с имейл вместо с username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        email = normalize_email_address(email)
        if not email:
            raise ValueError(_("The email address is required."))
        user = self.model(email=email, **extra_fields)
        # set_password(None) прави паролата неизползваема — без празна парола.
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError(_("Superuser must have is_staff=True."))
        if extra_fields.get("is_superuser") is not True:
            raise ValueError(_("Superuser must have is_superuser=True."))
        return self._create_user(email, password, **extra_fields)

    def get_by_natural_key(self, username):
        # Входът не зависи от регистъра на буквите в имейла.
        return self.get(**{self.model.USERNAME_FIELD: normalize_email_address(username)})


class User(AbstractUser):
    """
    Потребител на платформата.

    Входът е с имейл. Полето username от AbstractUser е премахнато,
    а date_joined е заменено с created_at (по ТЗ, раздел 7).
    Паролата се пази чрез стандартния механизъм на Django (хеш).
    """

    username = None
    date_joined = None

    email = models.EmailField(
        _("email address"),
        unique=True,
        error_messages={"unique": _("A user with this email address already exists.")},
    )
    first_name = models.CharField(_("first name"), max_length=150, blank=True)
    last_name = models.CharField(_("last name"), max_length=150, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["email"]
        constraints = [
            # Защита на ниво база: един и същ имейл с различен регистър
            # (Ivan@x.bg и ivan@x.bg) не може да съществува два пъти.
            models.UniqueConstraint(
                Lower("email"),
                name="accounts_user_email_ci_unique",
                violation_error_message=_("A user with this email address already exists."),
            ),
        ]

    def __str__(self):
        return self.email

    def clean(self):
        super().clean()
        self.email = normalize_email_address(self.email)

    def save(self, *args, **kwargs):
        self.email = normalize_email_address(self.email)
        super().save(*args, **kwargs)
