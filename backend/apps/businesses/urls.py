"""URL адреси на API на бизнесите (/api/businesses/...)."""
from django.urls import path

from apps.businesses import views

app_name = "businesses"

business_list = views.BusinessViewSet.as_view({"get": "list", "post": "create"})
business_detail = views.BusinessViewSet.as_view(
    {"get": "retrieve", "patch": "partial_update", "delete": "destroy"}
)
member_list = views.BusinessMemberViewSet.as_view({"get": "list"})
member_detail = views.BusinessMemberViewSet.as_view(
    {"get": "retrieve", "patch": "partial_update", "delete": "destroy"}
)

urlpatterns = [
    path("", business_list, name="business-list"),
    path("<int:pk>/", business_detail, name="business-detail"),
    # Вложените ресурси на бизнеса ползват <int:business_pk> (вж. BusinessScopedMixin).
    path("<int:business_pk>/members/", member_list, name="member-list"),
    path("<int:business_pk>/members/<int:pk>/", member_detail, name="member-detail"),
]
