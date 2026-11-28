"""API за импорт: качване на файл, права, изолация, частно хранилище, изтриване на файла."""
import tempfile
from pathlib import Path
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework.throttling import ScopedRateThrottle

from apps.data_import.models import ImportBatch, ImportStatus
from tests.test_businesses_api import BusinessAPITestCase
from tests.test_import_files import SALES_CSV, xlsx_bytes


def list_url(business_pk):
    return reverse("imports:import-list", kwargs={"business_pk": business_pk})


def detail_url(business_pk, pk):
    return reverse("imports:import-detail", kwargs={"business_pk": business_pk, "pk": pk})


def upload(name="продажби.csv", content=SALES_CSV.encode(), content_type="text/csv"):
    return SimpleUploadedFile(name, content, content_type=content_type)


class ImportAPITestCase(BusinessAPITestCase):
    def setUp(self):
        super().setUp()
        self.storage_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(override_settings(IMPORT_STORAGE_ROOT=self.storage_dir))
        cache.clear()
        self.enterContext(
            mock.patch.object(
                ScopedRateThrottle, "THROTTLE_RATES",
                {"import_upload": "1000/hour", "import_process": "1000/hour"},
            )
        )

    def post_file(self, file=None, data_type="sales", business=None, **extra):
        payload = {"data_type": data_type, **extra}
        if file is not False:
            payload["file"] = file or upload()
        return self.client.post(list_url((business or self.business).pk), payload, format="multipart")

    def stored_files(self):
        return sorted(p for p in self.storage_dir.rglob("*") if p.is_file())

    def make_batch(self, business=None, **kwargs):
        self.login(self.owner if (business or self.business) == self.business else self.stranger)
        response = self.post_file(business=business)
        self.assertEqual(response.status_code, 201, response.content)
        batch = ImportBatch.objects.get(pk=response.json()["id"])
        if kwargs:
            ImportBatch.objects.filter(pk=batch.pk).update(**kwargs)
            batch.refresh_from_db()
        self.client.logout()
        return batch


class UploadTests(ImportAPITestCase):
    def test_editor_uploads_csv(self):
        self.login(self.editor)
        response = self.post_file()
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["status"], "uploaded")
        self.assertEqual(body["data_type"], "sales")
        self.assertEqual(body["file_name"], "продажби.csv")
        self.assertEqual(body["file_type"], "csv")
        self.assertEqual(body["file_size"], len(SALES_CSV.encode()))
        self.assertEqual(body["columns"], ["Дата", "Продукт", "Количество", "Цена"])
        self.assertEqual(body["row_count"], 2)
        self.assertEqual(body["imported_records"], 0)
        self.assertEqual(body["rejected_records"], 0)
        self.assertEqual(body["uploaded_by"], self.editor.pk)
        self.assertEqual(body["sample_rows"][1], ["2026-03-02", "Кифла", "5", "0.80"])
        # Пътят на сървъра и вътрешните полета не се връщат.
        self.assertNotIn("file", body)
        self.assertNotIn("sha256", body)

        batch = ImportBatch.objects.get(pk=body["id"])
        self.assertEqual(batch.business, self.business)
        self.assertEqual(len(batch.sha256), 64)

    def test_file_is_stored_privately_under_random_name(self):
        self.login(self.editor)
        batch_id = self.post_file().json()["id"]
        batch = ImportBatch.objects.get(pk=batch_id)
        files = self.stored_files()
        self.assertEqual(len(files), 1)
        stored = files[0]
        self.assertEqual(stored.parent, self.storage_dir / "imports" / str(self.business.pk))
        self.assertRegex(stored.name, r"^[0-9a-f]{32}\.csv$")
        self.assertEqual(stored.read_bytes(), SALES_CSV.encode())
        self.assertEqual(Path(batch.file.path), stored)
        with self.assertRaises(NotImplementedError):
            batch.file.url

    def test_xlsx_upload(self):
        self.login(self.owner)
        content = xlsx_bytes([["Дата", "Сума", "Категория"], ["2026-03-01", 120.5, "наем"]])
        response = self.post_file(upload("разходи.xlsx", content, "application/vnd.ms-excel"), "expenses")
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["file_type"], "xlsx")
        self.assertEqual(body["columns"], ["Дата", "Сума", "Категория"])
        self.assertEqual(body["sample_rows"], [["2026-03-01", "120.5", "наем"]])
        self.assertRegex(self.stored_files()[0].name, r"^[0-9a-f]{32}\.xlsx$")

    def test_file_name_from_client_is_sanitized(self):
        self.login(self.editor)
        response = self.post_file(upload(name="../../etc/данни.csv"))
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["file_name"], "данни.csv")
        self.assertTrue(self.stored_files()[0].is_relative_to(self.storage_dir))

    def test_invalid_file_is_400_and_nothing_is_saved(self):
        self.login(self.editor)
        for file in (
            upload(name="data.xls"),
            upload(name="data.exe"),
            upload(content=b""),
            upload(content=b"a,b\n"),
            upload(content=b"a,a\n1,2\n"),
            upload(name="data.xlsx"),  # CSV текст с разширение .xlsx
            upload(content=xlsx_bytes([["a"], [1]])),  # XLSX с разширение .csv
        ):
            with self.subTest(name=file.name):
                response = self.post_file(file)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("file", response.json())
        self.assertEqual(ImportBatch.objects.count(), 0)
        self.assertEqual(self.stored_files(), [])

    def test_data_type_is_required_and_validated(self):
        self.login(self.editor)
        self.assertEqual(self.post_file(data_type="").status_code, 400)
        response = self.post_file(data_type="customers")
        self.assertEqual(response.status_code, 400)
        self.assertIn("data_type", response.json())
        self.assertEqual(self.stored_files(), [])

    def test_file_is_required(self):
        self.login(self.editor)
        response = self.post_file(file=False)
        self.assertEqual(response.status_code, 400)
        self.assertIn("file", response.json())

    def test_json_body_is_415(self):
        self.login(self.editor)
        response = self.client.post(list_url(self.business.pk), {"data_type": "sales"}, format="json")
        self.assertEqual(response.status_code, 415)

    @override_settings(IMPORT_MAX_FILE_SIZE=100)
    def test_file_over_size_limit_is_400(self):
        self.login(self.editor)
        response = self.post_file(upload(content=b"a\n" + b"1\n" * 100))
        self.assertEqual(response.status_code, 400)
        self.assertIn("file", response.json())

    @override_settings(IMPORT_MAX_FILE_SIZE=100)
    def test_huge_request_is_413_before_parsing(self):
        self.login(self.editor)
        response = self.post_file(upload(content=b"a\n" + b"1\n" * 100_000))
        self.assertEqual(response.status_code, 413)
        self.assertEqual(ImportBatch.objects.count(), 0)

    def test_business_in_payload_is_ignored(self):
        self.login(self.owner)
        response = self.post_file(business_id=self.other_business.pk, business=None)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(ImportBatch.objects.get().business, self.business)

    def test_status_and_counters_are_read_only(self):
        self.login(self.owner)
        response = self.post_file(status="completed", imported_records=100, row_count=5)
        body = response.json()
        self.assertEqual((body["status"], body["imported_records"], body["row_count"]), ("uploaded", 0, 2))

    def test_db_error_does_not_leave_file(self):
        self.login(self.owner)
        with mock.patch.object(ImportBatch, "_do_insert", side_effect=RuntimeError("db down")):
            with self.assertRaises(RuntimeError):
                self.post_file()
        self.assertEqual(self.stored_files(), [])

    def test_upload_is_throttled(self):
        self.login(self.editor)
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"import_upload": "2/hour"}):
            self.assertEqual(self.post_file().status_code, 201)
            self.assertEqual(self.post_file().status_code, 201)
            self.assertEqual(self.post_file().status_code, 429)
            # Четенето не се ограничава.
            self.assertEqual(self.client.get(list_url(self.business.pk)).status_code, 200)


class AccessTests(ImportAPITestCase):
    def setUp(self):
        super().setUp()
        self.mine = self.make_batch()
        self.foreign = self.make_batch(business=self.other_business)

    def test_anonymous_gets_403(self):
        self.assertEqual(self.client.get(list_url(self.business.pk)).status_code, 403)
        self.assertEqual(self.post_file().status_code, 403)

    def test_non_member_gets_404(self):
        self.login(self.stranger)
        self.assertEqual(self.client.get(list_url(self.business.pk)).status_code, 404)
        self.assertEqual(self.post_file().status_code, 404)
        self.assertEqual(self.client.get(detail_url(self.business.pk, self.mine.pk)).status_code, 404)
        self.assertEqual(self.client.delete(detail_url(self.business.pk, self.mine.pk)).status_code, 404)

    def test_viewer_has_no_access(self):
        # Файловете съдържат сурови данни — viewer не вижда импортите.
        self.login(self.viewer)
        self.assertEqual(self.client.get(list_url(self.business.pk)).status_code, 403)
        self.assertEqual(self.client.get(detail_url(self.business.pk, self.mine.pk)).status_code, 403)
        self.assertEqual(self.post_file().status_code, 403)
        self.assertEqual(self.client.delete(detail_url(self.business.pk, self.mine.pk)).status_code, 403)
        self.assertTrue(ImportBatch.objects.filter(pk=self.mine.pk).exists())

    def test_list_contains_only_own_business(self):
        self.login(self.editor)
        body = self.client.get(list_url(self.business.pk)).json()
        self.assertEqual(set(body), {"count", "next", "previous", "results"})
        self.assertEqual([item["id"] for item in body["results"]], [self.mine.pk])
        self.assertNotIn("sample_rows", body["results"][0])

    def test_foreign_batch_via_own_business_is_404(self):
        self.login(self.owner)
        url = detail_url(self.business.pk, self.foreign.pk)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertTrue(ImportBatch.objects.filter(pk=self.foreign.pk).exists())

    def test_detail(self):
        self.login(self.editor)
        response = self.client.get(detail_url(self.business.pk, self.mine.pk))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["columns"], ["Дата", "Продукт", "Количество", "Цена"])

    def test_put_and_patch_not_allowed(self):
        self.login(self.owner)
        url = detail_url(self.business.pk, self.mine.pk)
        self.assertEqual(self.client.patch(url, {"status": "completed"}, format="multipart").status_code, 405)
        self.assertEqual(self.client.put(url, {}, format="multipart").status_code, 405)

    def test_filters(self):
        expenses = self.make_batch(data_type="expenses", status=ImportStatus.FAILED)
        self.login(self.editor)
        url = list_url(self.business.pk)

        def ids(params):
            return [item["id"] for item in self.client.get(url, params).json()["results"]]

        self.assertEqual(ids({"data_type": "expenses"}), [expenses.pk])
        self.assertEqual(ids({"status": "uploaded"}), [self.mine.pk])
        self.assertEqual(ids({}), [expenses.pk, self.mine.pk])  # най-новите първи
        self.assertEqual(self.client.get(url, {"status": "done"}).status_code, 400)


class DeleteTests(ImportAPITestCase):
    def test_delete_removes_record_and_file(self):
        batch = self.make_batch()
        path = Path(batch.file.path)
        self.assertTrue(path.exists())
        self.login(self.editor)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(detail_url(self.business.pk, batch.pk))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(ImportBatch.objects.filter(pk=batch.pk).exists())
        self.assertFalse(path.exists())

    def test_completed_import_cannot_be_deleted(self):
        batch = self.make_batch(status=ImportStatus.COMPLETED)
        self.login(self.owner)
        response = self.client.delete(detail_url(self.business.pk, batch.pk))
        self.assertEqual(response.status_code, 409)
        self.assertTrue(Path(batch.file.path).exists())

    def test_deleting_business_removes_files(self):
        batch = self.make_batch()
        foreign = self.make_batch(business=self.other_business)
        with self.captureOnCommitCallbacks(execute=True):
            self.business.delete()
        self.assertFalse(Path(batch.file.path).exists())
        self.assertTrue(Path(foreign.file.path).exists())

    def test_file_is_kept_if_transaction_rolls_back(self):
        batch = self.make_batch()
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            batch.delete()
        self.assertEqual(len(callbacks), 1)
        self.assertTrue(Path(batch.file.path).exists())
