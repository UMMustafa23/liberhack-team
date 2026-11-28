"""URL адреси: /api/businesses/{business_pk}/reviews/..."""
from django.urls import path

from apps.reviews.views import ReviewViewSet

app_name = "reviews"

review_list = ReviewViewSet.as_view({"get": "list", "post": "create"})
review_detail = ReviewViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"})

urlpatterns = [
    path("", review_list, name="review-list"),
    path("<int:pk>/", review_detail, name="review-detail"),
]
