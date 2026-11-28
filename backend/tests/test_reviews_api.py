"""API на отзивите: CRUD, оценка 1–5, филтри, права, изолация."""
from datetime import date

from apps.reviews.models import Review
from tests.data_helpers import CommonResourceAPITests, ids, make_review
from tests.test_businesses_api import BusinessAPITestCase


class ReviewAPITests(CommonResourceAPITests, BusinessAPITestCase):
    resource = "review"
    model = Review
    patch_payload = {"rating": 4}

    def make_obj(self, business):
        return make_review(business)

    def create_payload(self):
        return {"rating": 3, "review_text": "Вкусно, но доставката е бавна.", "review_date": "2026-03-03"}

    def test_create(self):
        self.login(self.editor)
        response = self.client.post(self.url_list(), self.create_payload())
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["rating"], 3)
        self.assertEqual(set(body), {"id", "rating", "review_text", "review_date", "source", "import_batch", "created_at", "updated_at"})

    def test_rating_only_review_is_allowed(self):
        self.login(self.editor)
        response = self.client.post(self.url_list(), {"rating": 5, "review_date": "2026-03-03"})
        self.assertEqual(response.status_code, 201, response.content)

    def test_invalid_values_are_400(self):
        self.login(self.editor)
        for override in ({"rating": 0}, {"rating": 6}, {"rating": "abc"}, {"review_date": "вчера"}):
            with self.subTest(override=override):
                response = self.client.post(self.url_list(), {**self.create_payload(), **override})
                self.assertEqual(response.status_code, 400, response.content)

    def test_filters(self):
        bad = make_review(self.business, rating=1, review_date=date(2026, 3, 10))
        self.login(self.viewer)
        self.assertEqual(ids(self.client.get(self.url_list(), {"rating": 1})), [bad.pk])
        self.assertEqual(ids(self.client.get(self.url_list(), {"date_from": "2026-03-05"})), [bad.pk])
        self.assertEqual(self.client.get(self.url_list(), {"rating": 7}).status_code, 400)
