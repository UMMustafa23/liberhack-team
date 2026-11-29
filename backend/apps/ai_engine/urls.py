"""URL адреси: /api/businesses/{business_pk}/mentor/..."""
from django.urls import path

from apps.ai_engine.views import MentorConversationViewSet

app_name = "mentor"

ask = MentorConversationViewSet.as_view({"post": "ask"})
conversation_list = MentorConversationViewSet.as_view({"get": "list"})
conversation_detail = MentorConversationViewSet.as_view({"get": "retrieve", "delete": "destroy"})

urlpatterns = [
    path("ask/", ask, name="ask"),
    path("conversations/", conversation_list, name="conversation-list"),
    path("conversations/<int:pk>/", conversation_detail, name="conversation-detail"),
]
