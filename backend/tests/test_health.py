"""Тестове за GET /api/health/."""
from unittest import mock

from django.db import OperationalError, connection
from django.test import TestCase
from django.urls import reverse


class DatabaseConnectionTests(TestCase):
    def test_database_is_postgresql(self):
        self.assertEqual(connection.vendor, "postgresql")

    def test_database_accepts_queries(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            self.assertEqual(cursor.fetchone(), (1,))


class HealthCheckTests(TestCase):
    url = reverse("health")

    def test_returns_ok_without_authentication(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})

    def test_returns_503_when_database_is_unavailable(self):
        with mock.patch(
            "config.views.connection.cursor",
            side_effect=OperationalError("could not connect to host db, password=secret"),
        ):
            with self.assertLogs("config.views", level="ERROR"):
                response = self.client.get(self.url)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "error", "database": "unavailable"})
        # Текстът на грешката не трябва да изтича към клиента.
        self.assertNotIn(b"secret", response.content)
        self.assertNotIn(b"host", response.content)

    def test_only_get_is_allowed(self):
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 405)


class DefaultPermissionsTests(TestCase):
    def test_api_requires_authentication_by_default(self):
        from rest_framework.settings import api_settings
        from rest_framework.permissions import IsAuthenticated

        self.assertEqual(api_settings.DEFAULT_PERMISSION_CLASSES, [IsAuthenticated])
