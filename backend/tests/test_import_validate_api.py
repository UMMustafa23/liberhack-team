"""API за валидация на импорт: POST .../imports/{id}/validate/ и GET .../imports/{id}/validation/."""
from unittest import mock

from django.urls import reverse

from apps.data_import.models import ImportBatch, ImportStatus
from tests.data_helpers import make_product
from tests.test_import_mapping_api import MappingAPITestCase, mapping_url

SALES = "Дата;Артикул;Бр.;Ед. цена\n01.03.2026;Хляб;2;2,50\n02.03.2026;Кифла;1;0,80\n03.03.2026;Хляб;-1;2,50\n"


def validate_url(business_pk, pk):
    return reverse("imports:import-validate", kwargs={"business_pk": business_pk, "pk": pk})


def validation_url(business_pk, pk):
    return reverse("imports:import-validation", kwargs={"business_pk": business_pk, "pk": pk})


class ProcessAPITestCase(MappingAPITestCase):
    def setUp(self):
        super().setUp()
        self.bread = make_product(self.business, name="Хляб", price="2.50")

    def mapped_batch(self, content=SALES, data_type="sales", mapping=None):
        batch = self.upload_batch(content, data_type=data_type)
        if mapping is None:
            mapping = self.valid_mapping() if data_type == "sales" else batch.column_mapping
        response = self.put_mapping(batch, mapping)
        self.assertEqual(response.status_code, 200, response.content)
        batch.refresh_from_db()
        return batch

    def post_validate(self, batch, options=None, business=None):
        url = validate_url((business or self.business).pk, batch.pk)
        return self.client.post(url, options or {}, format="json")


class ValidateTests(ProcessAPITestCase):
    def test_validate_returns_report_and_sets_status(self):
        batch = self.mapped_batch()
        response = self.post_validate(batch)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["id"], batch.pk)
        self.assertEqual(body["status"], "validated")
        self.assertEqual(body["summary"]["total_rows"], 3)
        self.assertEqual(body["summary"]["valid_rows"], 1)
        self.assertEqual(body["summary"]["error_rows"], 2)
        self.assertEqual(body["summary"]["blocking"], ["has_errors"])
        self.assertFalse(body["summary"]["can_confirm"])
        self.assertEqual(body["unknown_products"], [{"name": "Кифла", "rows": 1, "can_create": True}])
        self.assertEqual([(r["row"], r["status"]) for r in body["rows"]], [(3, "error"), (4, "error")])
        self.assertEqual(body["rows"][0]["errors"]["product"][0]["code"], "unknown_product")
        self.assertEqual(body["rows"][1]["errors"]["quantity"][0]["code"], "negative_value")

        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.VALIDATED)
        self.assertIsNotNone(batch.validated_at)
        self.assertEqual(batch.validation_report["summary"], body["summary"])
        # Валидацията не записва данни.
        self.assertEqual(self.bread.sales.count(), 0)

    def test_options_change_the_report(self):
        batch = self.mapped_batch()
        body = self.post_validate(batch, {"create_missing_products": True, "skip_invalid_rows": True}).json()
        self.assertEqual(body["summary"]["will_import"], 2)
        self.assertEqual(body["summary"]["new_products"], 1)
        self.assertTrue(body["summary"]["can_confirm"])
        self.assertTrue(body["options"]["create_missing_products"])

    def test_validation_can_be_repeated(self):
        batch = self.mapped_batch()
        self.assertEqual(self.post_validate(batch).status_code, 200)
        make_product(self.business, name="Кифла", price="0.80")
        body = self.post_validate(batch).json()
        self.assertEqual(body["summary"]["error_rows"], 1)

    def test_get_validation(self):
        batch = self.mapped_batch()
        self.assertEqual(self.client.get(validation_url(self.business.pk, batch.pk)).status_code, 409)
        report = self.post_validate(batch).json()
        response = self.client.get(validation_url(self.business.pk, batch.pk))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), report)

    def test_new_mapping_clears_validation(self):
        batch = self.mapped_batch()
        self.post_validate(batch)
        self.assertEqual(self.put_mapping(batch, self.valid_mapping(unit_price=None)).status_code, 200)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.MAPPED)
        self.assertEqual(batch.validation_report, {})
        self.assertIsNone(batch.validated_at)
        self.assertEqual(self.client.get(validation_url(self.business.pk, batch.pk)).status_code, 409)

    def test_uploaded_batch_needs_mapping_first(self):
        batch = self.upload_batch()
        response = self.post_validate(batch)
        self.assertEqual(response.status_code, 409)
        self.assertIn("mapping", response.json()["detail"])

    def test_completed_and_failed_cannot_be_validated(self):
        batch = self.mapped_batch()
        for status in (ImportStatus.COMPLETED, ImportStatus.FAILED):
            ImportBatch.objects.filter(pk=batch.pk).update(status=status)
            with self.subTest(status=status):
                self.assertEqual(self.post_validate(batch).status_code, 409)

    def test_invalid_options(self):
        batch = self.mapped_batch()
        response = self.post_validate(batch, {"skip_invalid_rows": "maybe"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("skip_invalid_rows", response.json())

    def test_invalid_stored_mapping_is_400(self):
        batch = self.mapped_batch()
        ImportBatch.objects.filter(pk=batch.pk).update(column_mapping={"product": "Няма такава"})
        response = self.post_validate(batch)
        self.assertEqual(response.status_code, 400)
        self.assertIn("mapping", response.json())

    def test_missing_file_is_409(self):
        batch = self.mapped_batch()
        batch.file.storage.delete(batch.file.name)
        response = self.post_validate(batch)
        self.assertEqual(response.status_code, 409)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.MAPPED)

    def test_report_is_cut_to_setting(self):
        rows = "".join(f"0{d}.03.2026;Хляб;-1;2\n" for d in range(1, 6))
        batch = self.mapped_batch("Дата;Артикул;Бр.;Ед. цена\n" + rows)
        with self.settings(IMPORT_REPORT_MAX_ROWS=2):
            body = self.post_validate(batch).json()
        self.assertEqual(len(body["rows"]), 2)
        self.assertTrue(body["rows_truncated"])

    def test_expenses(self):
        batch = self.mapped_batch("Дата;Сума;Категория\n01.03.2026;500;наем\n02.03.2026;120;Хигиенни\n",
                                  data_type="expenses")
        body = self.post_validate(batch).json()
        self.assertEqual(body["summary"]["will_import"], 2)
        self.assertEqual(body["rows"][0]["warnings"]["category"][0]["code"], "unknown_category")
        self.assertNotIn("unknown_products", body)


class ValidateAccessTests(ProcessAPITestCase):
    def test_anonymous_viewer_and_stranger(self):
        batch = self.mapped_batch()
        self.client.logout()
        self.assertEqual(self.post_validate(batch).status_code, 403)
        self.login(self.viewer)
        self.assertEqual(self.post_validate(batch).status_code, 403)
        self.assertEqual(self.client.get(validation_url(self.business.pk, batch.pk)).status_code, 403)
        self.login(self.stranger)
        self.assertEqual(self.post_validate(batch).status_code, 404)
        self.assertEqual(self.post_validate(batch, business=self.other_business).status_code, 404)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.MAPPED)

    def test_owner_and_editor(self):
        batch = self.mapped_batch()
        for user in (self.editor, self.owner):
            with self.subTest(user=user.email):
                self.login(user)
                self.assertEqual(self.post_validate(batch).status_code, 200)

    def test_only_json(self):
        batch = self.mapped_batch()
        response = self.client.post(validate_url(self.business.pk, batch.pk), {"skip_duplicates": "true"},
                                    format="multipart")
        self.assertEqual(response.status_code, 415)

    def test_throttle_scope(self):
        batch = self.mapped_batch()
        with mock.patch("rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES",
                        {"import_upload": "1000/hour", "import_process": "1/hour"}):
            self.assertEqual(self.post_validate(batch).status_code, 200)
            self.assertEqual(self.post_validate(batch).status_code, 429)
            # Четенето на отчета не се ограничава.
            self.assertEqual(self.client.get(validation_url(self.business.pk, batch.pk)).status_code, 200)

    def test_mapping_endpoint_reports_validated_as_confirmed(self):
        batch = self.mapped_batch()
        self.post_validate(batch)
        body = self.client.get(mapping_url(self.business.pk, batch.pk)).json()
        self.assertEqual(body["status"], "validated")
        self.assertTrue(body["confirmed"])
