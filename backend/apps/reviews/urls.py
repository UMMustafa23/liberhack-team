"""URL адреси: /api/businesses/{business_pk}/reviews/..."""
from django.urls import path

from apps.reviews.views import ReviewAnalysisViewSet, ReviewViewSet

app_name = "reviews"

review_list = ReviewViewSet.as_view({"get": "list", "post": "create"})
review_detail = ReviewViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"})
analysis_list = ReviewAnalysisViewSet.as_view({"get": "list", "post": "create"})
analysis_detail = ReviewAnalysisViewSet.as_view({"get": "retrieve"})

urlpatterns = [
    path("", review_list, name="review-list"),
    path("<int:pk>/", review_detail, name="review-detail"),
    path("analysis/", analysis_list, name="analysis-list"),
    path("analysis/<int:pk>/", analysis_detail, name="analysis-detail"),
]
