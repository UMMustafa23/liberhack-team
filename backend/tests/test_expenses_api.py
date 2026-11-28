"""API на разходите: CRUD, валидация, филтри, права, изолация."""
from datetime import date

from apps.expenses.models import Expense
from tests.data_helpers import CommonResourceAPITests, ids, make_expense
from tests.test_businesses_api import BusinessAPITestCase


class ExpenseAPITests(CommonResourceAPITests, BusinessAPITestCase):
    resource = "expense"
    model = Expense
    patch_payload = {"amount": "250.00"}

    def make_obj(self, business):
        return make_expense(business)

    def create_payload(self):
        return {"category": "rent", "amount": "800.00", "expense_date": "2026-03-01", "description": "Наем март"}

    def test_create(self):
        self.login(self.editor)
        response = self.client.post(self.url_list(), self.create_payload())
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["amount"], "800.00")
        self.assertEqual(body["category"], "rent")
        self.assertEqual(body["source"], "manual")

    def test_category_defaults_to_other(self):
        self.login(self.editor)
        response = self.client.post(self.url_list(), {"amount": "5", "expense_date": "2026-03-01"})
        self.assertEqual(response.json()["category"], "other")

    def test_invalid_values_are_400(self):
        self.login(self.editor)
        for override in (
            {"amount": "0"},
            {"amount": "-10"},
            {"category": "coffee"},
            {"expense_date": "2026-13-01"},
            {"expense_date": None},
        ):
            with self.subTest(override=override):
                response = self.client.post(self.url_list(), {**self.create_payload(), **override})
                self.assertEqual(response.status_code, 400, response.content)

    def test_filters(self):
        feb = make_expense(self.business, expense_date=date(2026, 2, 28), category="rent")
        apr = make_expense(self.business, expense_date=date(2026, 4, 1), category="marketing")
        self.login(self.viewer)
        response = self.client.get(self.url_list(), {"date_from": "2026-03-01", "date_to": "2026-03-31"})
        self.assertEqual(ids(response), [self.mine.pk])
        self.assertEqual(ids(self.client.get(self.url_list(), {"date_to": "2026-02-28"})), [feb.pk])
        self.assertEqual(ids(self.client.get(self.url_list(), {"category": "marketing"})), [apr.pk])
        self.assertEqual(self.client.get(self.url_list(), {"category": "coffee"}).status_code, 400)
        # Подредба: най-новите първи.
        self.assertEqual(ids(self.client.get(self.url_list())), [apr.pk, self.mine.pk, feb.pk])
