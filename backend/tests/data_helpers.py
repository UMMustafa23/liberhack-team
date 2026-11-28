"""Общи помощници за тестовете на бизнес данните (продукти, продажби, разходи, отзиви)."""
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.urls import reverse

from apps.expenses.models import Expense
from apps.products.models import Product
from apps.reviews.models import Review
from apps.sales.models import Sale

SOFIA = ZoneInfo("Europe/Sofia")


def sofia(*args) -> datetime:
    """Aware datetime по местно време (Europe/Sofia)."""
    return datetime(*args, tzinfo=SOFIA)


def list_url(resource, business_pk):
    return reverse(f"{resource}s:{resource}-list", kwargs={"business_pk": business_pk})


def detail_url(resource, business_pk, pk):
    return reverse(f"{resource}s:{resource}-detail", kwargs={"business_pk": business_pk, "pk": pk})


def make_product(business, name="Хляб", price="2.50", cost="1.00", **kwargs):
    return Product.objects.create(
        business=business,
        name=name,
        selling_price=Decimal(price),
        unit_cost=None if cost is None else Decimal(cost),
        **kwargs,
    )


def make_sale(product, quantity="1", unit_price=None, sold_at=None, **kwargs):
    return Sale.objects.create(
        business=product.business,
        product=product,
        quantity=Decimal(quantity),
        unit_price=Decimal(unit_price) if unit_price is not None else product.selling_price,
        sold_at=sold_at or sofia(2026, 3, 1, 12, 0),
        **kwargs,
    )


def make_expense(business, amount="100.00", expense_date=None, category="ingredients", **kwargs):
    return Expense.objects.create(
        business=business,
        amount=Decimal(amount),
        expense_date=expense_date or date(2026, 3, 1),
        category=category,
        **kwargs,
    )


def make_review(business, rating=5, review_date=None, review_text="Много вкусно!", **kwargs):
    return Review.objects.create(
        business=business,
        rating=rating,
        review_date=review_date or date(2026, 3, 1),
        review_text=review_text,
        **kwargs,
    )


def ids(response):
    """id-тата от пагиниран отговор."""
    return [item["id"] for item in response.json()["results"]]


class CommonResourceAPITests:
    """
    Общи тестове за права и изолация, еднакви за products/sales/expenses/reviews.

    Наследникът (заедно с BusinessAPITestCase) задава:
      resource      — "product", "sale", ...
      model         — класът на модела
      make_obj(business) — създава запис в бизнеса
      create_payload()   — валидно тяло за POST
      patch_payload      — валидно тяло за PATCH
    """

    resource = None
    model = None
    patch_payload = None

    def make_obj(self, business):
        raise NotImplementedError

    def create_payload(self):
        raise NotImplementedError

    def setUp(self):
        super().setUp()
        self.mine = self.make_obj(self.business)
        self.foreign = self.make_obj(self.other_business)

    def url_list(self, business=None):
        return list_url(self.resource, (business or self.business).pk)

    def url_detail(self, obj, business=None):
        return detail_url(self.resource, (business or self.business).pk, obj.pk)

    # --- достъп ---

    def test_anonymous_gets_403(self):
        self.assertEqual(self.client.get(self.url_list()).status_code, 403)
        self.assertEqual(self.client.post(self.url_list(), self.create_payload()).status_code, 403)

    def test_non_member_gets_404(self):
        self.login(self.stranger)
        self.assertEqual(self.client.get(self.url_list()).status_code, 404)
        self.assertEqual(self.client.post(self.url_list(), self.create_payload()).status_code, 404)
        self.assertEqual(self.client.get(self.url_detail(self.mine)).status_code, 404)
        self.assertEqual(self.client.get(list_url(self.resource, 999999)).status_code, 404)

    def test_viewer_can_read_but_not_write(self):
        self.login(self.viewer)
        self.assertEqual(self.client.get(self.url_list()).status_code, 200)
        self.assertEqual(self.client.get(self.url_detail(self.mine)).status_code, 200)
        self.assertEqual(self.client.post(self.url_list(), self.create_payload()).status_code, 403)
        self.assertEqual(self.client.patch(self.url_detail(self.mine), self.patch_payload).status_code, 403)
        self.assertEqual(self.client.delete(self.url_detail(self.mine)).status_code, 403)
        self.assertTrue(self.model.objects.filter(pk=self.mine.pk).exists())

    def test_editor_and_owner_can_write(self):
        for user in (self.editor, self.owner):
            with self.subTest(user=user.email):
                self.login(user)
                response = self.client.post(self.url_list(), self.create_payload())
                self.assertEqual(response.status_code, 201, response.content)
                obj_id = response.json()["id"]
                self.assertEqual(self.model.objects.get(pk=obj_id).business, self.business)
                url = detail_url(self.resource, self.business.pk, obj_id)
                self.assertEqual(self.client.patch(url, self.patch_payload).status_code, 200)
                self.assertEqual(self.client.delete(url).status_code, 204)
                self.assertFalse(self.model.objects.filter(pk=obj_id).exists())

    def test_put_not_allowed(self):
        self.login(self.owner)
        self.assertEqual(self.client.put(self.url_detail(self.mine), self.create_payload()).status_code, 405)

    # --- изолация между бизнеси ---

    def test_list_contains_only_own_business(self):
        self.login(self.owner)
        response = self.client.get(self.url_list())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ids(response), [self.mine.pk])

    def test_foreign_object_via_own_business_is_404(self):
        self.login(self.owner)
        url = self.url_detail(self.foreign)  # моят business_pk, чуждо id
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, self.patch_payload).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertTrue(self.model.objects.filter(pk=self.foreign.pk).exists())

    def test_foreign_business_url_is_404(self):
        self.login(self.owner)
        url = self.url_detail(self.foreign, business=self.other_business)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(self.client.get(self.url_list(self.other_business)).status_code, 404)

    def test_business_in_payload_is_ignored(self):
        self.login(self.owner)
        payload = {**self.create_payload(), "business": self.other_business.pk}
        response = self.client.post(self.url_list(), payload)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.model.objects.get(pk=response.json()["id"]).business, self.business)

    def test_source_is_read_only(self):
        if not any(f.name == "source" for f in self.model._meta.fields):
            return
        self.login(self.owner)
        payload = {**self.create_payload(), "source": "import"}
        response = self.client.post(self.url_list(), payload)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["source"], "manual")

    # --- пагинация ---

    def test_list_is_paginated(self):
        self.login(self.owner)
        body = self.client.get(self.url_list()).json()
        self.assertEqual(set(body), {"count", "next", "previous", "results"})
        self.assertEqual(body["count"], 1)
