"""URL адреси: /api/businesses/{business_pk}/recommendations/..."""
from django.urls import path

from apps.recommendations.views import RecommendationViewSet

app_name = "recommendations"

recommendation_list = RecommendationViewSet.as_view({"get": "list"})
recommendation_detail = RecommendationViewSet.as_view({"get": "retrieve", "patch": "partial_update"})
generate = RecommendationViewSet.as_view({"post": "generate"})

urlpatterns = [
    path("", recommendation_list, name="recommendation-list"),
    path("generate/", generate, name="generate"),
    path("<int:pk>/", recommendation_detail, name="recommendation-detail"),
]
