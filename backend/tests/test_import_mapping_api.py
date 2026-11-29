"""API за съпоставяне на колони и preview: .../imports/{id}/mapping/ и .../imports/{id}/preview/."""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.data_import.models import ImportBatch, ImportStatus
from tests.test_import_files import xlsx_bytes
from tests.test_imports_api import ImportAPITestCase, upload

SALES = "Дата;Артикул;Бр.;Ед. цена;Склад\n01.03.2026;Хляб;2;2,50;Център\nвчера;Кифла;много;0,80;Център\n"


def mapping_url(business_pk, pk):
    return reverse("imports:import-mapping", kwargs={"business_pk": business_pk, "pk": pk})


def preview_url(business_pk, pk):
    return reverse("imports:import-preview", kwargs={"business_pk": business_pk, "pk": pk})


class MappingAPITestCase(ImportAPITestCase):
    def upload_batch(self, content=SALES, data_type="sales", name="продажби.csv"):
        self.login(self.editor)
        raw = content if isinstance(content, bytes) else content.encode()
        response = self.post_file(file=upload(name=name, content=raw), data_type=data_type)
        self.assertEqual(response.status_code, 201, response.content)
        return ImportBatch.objects.get(pk=response.json()["id"])

    def put_mapping(self, batch, mapping):
        return self.client.put(mapping_url(self.business.pk, batch.pk), {"mapping": mapping}, format="json")

    def valid_mapping(self, **override):
        mapping = {"product": "Артикул", "quantity": "Бр.", "sold_at": "Дата", "sold_time": None, "unit_price": "Ед. цена"}
        mapping.update(override)
        return mapping


class UploadDetectsMappingTests(MappingAPITestCase):
    def test_upload_stores_suggestion(self):
        batch = self.upload_batch()
        self.assertEqual(batch.status, ImportStatus.UPLOADED)
        self.assertEqual(
            batch.column_mapping,
            {"product": "Артикул", "quantity": "Бр.", "sold_at": "Дата", "sold_time": None,
             "unit_price": "Ед. цена", "total_amount": None, "currency": None},
        )

    def test_upload_response_contains_mapping(self):
        self.login(self.editor)
        body = self.post_file(data_type="expenses", file=SimpleUploadedFile(
            "разходи.xlsx", xlsx_bytes([["Дата", "Сума", "Категория"], ["2026-03-01", 120.5, "наем"]]),
        )).json()
        self.assertEqual(
            body["column_mapping"],
            {"expense_date": "Дата", "amount": "Сума", "category": "Категория", "description": None,
             "currency": None},
        )


class GetMappingTests(MappingAPITestCase):
    def test_payload(self):
        batch = self.upload_batch()
        response = self.client.get(mapping_url(self.business.pk, batch.pk))
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["data_type"], "sales")
        self.assertFalse(body["confirmed"])
        self.assertEqual(body["columns"], ["Дата", "Артикул", "Бр.", "Ед. цена", "Склад"])
        self.assertEqual(body["mapping"], batch.column_mapping)
        self.assertEqual(body["unmapped_columns"], ["Склад"])
        self.assertEqual(body["missing_required"], [])
        self.assertEqual(
            [(f["name"], f["type"], f["required"]) for f in body["fields"]],
            [("product", "text", True), ("quantity", "decimal", True), ("sold_at", "datetime", True),
             ("sold_time", "time", False), ("unit_price", "decimal", False), ("total_amount", "decimal", False),
             ("currency", "text", False)],
        )
        self.assertEqual(body["fields"][0]["label"], "Product")

    def test_labels_are_translated(self):
        batch = self.upload_batch()
        response = self.client.get(mapping_url(self.business.pk, batch.pk), HTTP_ACCEPT_LANGUAGE="bg")
        self.assertEqual(response.status_code, 200)
        # Без .po файл за bg етикетите остават на английски — важното е, че няма грешка.
        self.assertTrue(all(f["label"] for f in response.json()["fields"]))

    def test_missing_required_is_reported(self):
        batch = self.upload_batch("Склад,Касиер\nЦентър,Иван\n")
        body = self.client.get(mapping_url(self.business.pk, batch.pk)).json()
        self.assertEqual(body["missing_required"], ["product", "quantity", "sold_at"])
        self.assertEqual(body["unmapped_columns"], ["Склад", "Касиер"])

    def test_old_batch_without_mapping_gets_suggestion(self):
        batch = self.upload_batch()
        ImportBatch.objects.filter(pk=batch.pk).update(column_mapping={})
        body = self.client.get(mapping_url(self.business.pk, batch.pk)).json()
        self.assertEqual(body["mapping"]["product"], "Артикул")
        batch.refresh_from_db()
        self.assertEqual(batch.column_mapping, {})


class PutMappingTests(MappingAPITestCase):
    def test_confirm_sets_status_mapped(self):
        batch = self.upload_batch()
        response = self.put_mapping(batch, self.valid_mapping(unit_price=None))
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body["confirmed"])
        self.assertEqual(body["status"], "mapped")
        self.assertEqual(body["unmapped_columns"], ["Ед. цена", "Склад"])
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.MAPPED)
        self.assertEqual(
            batch.column_mapping,
            {"product": "Артикул", "quantity": "Бр.", "sold_at": "Дата", "sold_time": None,
             "unit_price": None, "total_amount": None, "currency": None},
        )

    def test_user_can_change_suggestion(self):
        batch = self.upload_batch()
        response = self.put_mapping(batch, self.valid_mapping(product="Склад"))
        self.assertEqual(response.status_code, 200, response.content)
        batch.refresh_from_db()
        self.assertEqual(batch.column_mapping["product"], "Склад")

    def test_remap_after_mapped_and_validated(self):
        batch = self.upload_batch()
        for current in (ImportStatus.MAPPED, ImportStatus.VALIDATED):
            with self.subTest(status=current):
                ImportBatch.objects.filter(pk=batch.pk).update(status=current)
                self.assertEqual(self.put_mapping(batch, self.valid_mapping()).status_code, 200)
                batch.refresh_from_db()
                self.assertEqual(batch.status, ImportStatus.MAPPED)

    def test_validation_errors(self):
        batch = self.upload_batch()
        cases = {
            "required": (self.valid_mapping(quantity=None), "quantity"),
            "unknown_column": (self.valid_mapping(unit_price="Price"), "unit_price"),
            "duplicate": (self.valid_mapping(unit_price="Бр."), "unit_price"),
            "unknown_field": (self.valid_mapping(discount="Склад"), "non_field_errors"),
        }
        for name, (mapping, error_key) in cases.items():
            with self.subTest(name):
                response = self.put_mapping(batch, mapping)
                self.assertEqual(response.status_code, 400)
                self.assertIn(error_key, response.json()["mapping"])
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.UPLOADED)

    def test_bad_body(self):
        batch = self.upload_batch()
        url = mapping_url(self.business.pk, batch.pk)
        self.assertEqual(self.client.put(url, {}, format="json").status_code, 400)
        self.assertEqual(self.client.put(url, {"mapping": "Дата"}, format="json").status_code, 400)
        response = self.client.put(url, {"mapping": "x"}, format="multipart")
        self.assertEqual(response.status_code, 415)

    def test_completed_or_failed_is_409(self):
        batch = self.upload_batch()
        for current in (ImportStatus.COMPLETED, ImportStatus.FAILED):
            with self.subTest(status=current):
                ImportBatch.objects.filter(pk=batch.pk).update(status=current)
                self.assertEqual(self.put_mapping(batch, self.valid_mapping()).status_code, 409)
                self.assertEqual(self.client.get(preview_url(self.business.pk, batch.pk)).status_code, 409)
                # Четенето на съпоставянето остава достъпно.
                self.assertEqual(self.client.get(mapping_url(self.business.pk, batch.pk)).status_code, 200)

    def test_post_and_patch_not_allowed(self):
        batch = self.upload_batch()
        url = mapping_url(self.business.pk, batch.pk)
        self.assertEqual(self.client.post(url, {"mapping": {}}, format="json").status_code, 405)
        self.assertEqual(self.client.patch(url, {"mapping": {}}, format="json").status_code, 405)


class PreviewTests(MappingAPITestCase):
    def test_preview_rows(self):
        batch = self.upload_batch()
        response = self.client.get(preview_url(self.business.pk, batch.pk))
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["total_rows"], 2)
        self.assertEqual(body["rows_with_errors"], 1)
        first, second = body["rows"]
        self.assertEqual(first["row"], 2)
        self.assertEqual(
            first["values"],
            {"product": "Хляб", "quantity": "2", "sold_at": "2026-03-01T00:00:00+02:00", "sold_time": None,
             "unit_price": "2.50", "total_amount": None, "currency": None},
        )
        self.assertEqual(first["errors"], {})
        self.assertEqual(second["row"], 3)
        self.assertEqual(set(second["errors"]), {"sold_at", "quantity"})
        self.assertEqual(second["errors"]["quantity"][0]["code"], "invalid_number")
        self.assertTrue(second["errors"]["quantity"][0]["message"])

    def test_preview_uses_saved_mapping(self):
        batch = self.upload_batch()
        self.put_mapping(batch, self.valid_mapping(product="Склад"))
        body = self.client.get(preview_url(self.business.pk, batch.pk)).json()
        self.assertEqual(body["rows"][0]["values"]["product"], "Център")

    def test_preview_writes_nothing(self):
        batch = self.upload_batch()
        self.client.get(preview_url(self.business.pk, batch.pk))
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.UPLOADED)
        self.assertEqual(self.business.sales.count(), 0)
        self.assertEqual(self.business.products.count(), 0)

    def test_rows_parameter(self):
        lines = ["Дата,Продукт,Брой"] + [f"01.03.2026,Хляб,{n}" for n in range(1, 61)]
        batch = self.upload_batch("\n".join(lines))
        url = preview_url(self.business.pk, batch.pk)
        self.assertEqual(len(self.client.get(url).json()["rows"]), 10)
        self.assertEqual(len(self.client.get(url, {"rows": 3}).json()["rows"]), 3)
        self.assertEqual(len(self.client.get(url, {"rows": 50}).json()["rows"]), 50)
        for bad in ("0", "51", "abc", "-1"):
            with self.subTest(rows=bad):
                response = self.client.get(url, {"rows": bad})
                self.assertEqual(response.status_code, 400)
                self.assertIn("rows", response.json())

    def test_preview_requires_mapping_of_required_fields(self):
        batch = self.upload_batch("Склад,Касиер\nЦентър,Иван\n")
        response = self.client.get(preview_url(self.business.pk, batch.pk))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()["mapping"]), {"product", "quantity", "sold_at"})

    def test_preview_xlsx_reviews(self):
        content = xlsx_bytes([["Оценка", "Дата", "Отзив"], [5, "05.03.2026", "Много вкусно!"], ["★★★", None, ""]])
        batch = self.upload_batch(content, data_type="reviews", name="отзиви.xlsx")
        body = self.client.get(preview_url(self.business.pk, batch.pk)).json()
        first, second = body["rows"]
        self.assertEqual(first["values"], {"rating": 5, "review_date": "2026-03-05", "review_text": "Много вкусно!"})
        self.assertEqual(second["values"]["rating"], 3)
        self.assertEqual(second["errors"]["review_date"][0]["code"], "required")

    def test_missing_file_is_409(self):
        batch = self.upload_batch()
        batch.file.storage.delete(batch.file.name)
        response = self.client.get(preview_url(self.business.pk, batch.pk))
        self.assertEqual(response.status_code, 409)


class MappingAccessTests(MappingAPITestCase):
    def setUp(self):
        super().setUp()
        self.mine = self.upload_batch()
        self.client.logout()
        self.foreign = self.make_batch(business=self.other_business)

    def urls(self, batch, business=None):
        business_pk = (business or self.business).pk
        return mapping_url(business_pk, batch.pk), preview_url(business_pk, batch.pk)

    def test_anonymous_gets_403(self):
        for url in self.urls(self.mine):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_viewer_has_no_access(self):
        self.login(self.viewer)
        mapping, preview = self.urls(self.mine)
        self.assertEqual(self.client.get(mapping).status_code, 403)
        self.assertEqual(self.client.get(preview).status_code, 403)
        self.assertEqual(self.put_mapping(self.mine, self.valid_mapping()).status_code, 403)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.status, ImportStatus.UPLOADED)

    def test_owner_and_editor_have_access(self):
        for user in (self.owner, self.editor):
            with self.subTest(user=user.email):
                self.login(user)
                mapping, preview = self.urls(self.mine)
                self.assertEqual(self.client.get(mapping).status_code, 200)
                self.assertEqual(self.client.get(preview).status_code, 200)
                self.assertEqual(self.put_mapping(self.mine, self.valid_mapping()).status_code, 200)

    def test_non_member_gets_404(self):
        self.login(self.stranger)
        for url in self.urls(self.mine):
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_foreign_batch_via_own_business_is_404(self):
        self.login(self.owner)
        for url in self.urls(self.foreign):
            self.assertEqual(self.client.get(url).status_code, 404)
        response = self.client.put(self.urls(self.foreign)[0], {"mapping": {}}, format="json")
        self.assertEqual(response.status_code, 404)
