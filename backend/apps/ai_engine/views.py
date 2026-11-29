"""
AI Mentor: /api/businesses/{business_pk}/mentor/...

POST .../mentor/ask/ {"question", "conversation_id"?, "date_from"?, "date_to"?} — въпрос (editor+,
    защото харчи от лимита на LLM). Без дати — последните 30 дни, най-много 365 дни.
GET  .../mentor/conversations/ — беседите на текущия потребител, най-новите първи.
GET  .../mentor/conversations/{id}/ — беседата с всички въпроси и отговори.
DELETE .../mentor/conversations/{id}/

Беседите са лични: всеки член вижда и трие само своите (и owner не вижда чуждите).
"""
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.ai_engine.api import ai_error_response, parse_period
from apps.ai_engine.models import MentorConversation
from apps.ai_engine.serializers import (
    MentorAskSerializer,
    MentorConversationDetailSerializer,
    MentorConversationSerializer,
    MentorTurnSerializer,
)
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.models import MembershipRole
from apps.businesses.pagination import BusinessDataPagination
from services.ai.errors import AIError
from services.ai.mentor import NoBusinessData, ask_mentor

DEFAULT_PERIOD_DAYS = 30
MAX_PERIOD_DAYS = 365


class MentorConversationViewSet(
    BusinessScopedMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    queryset = MentorConversation.objects.all()
    pagination_class = BusinessDataPagination

    def get_required_role(self, request) -> str:
        return MembershipRole.EDITOR if self.action == "ask" else MembershipRole.VIEWER

    def get_queryset(self):
        return super().get_queryset().filter(created_by=self.request.user)

    def get_serializer_class(self):
        if self.action == "retrieve":
            return MentorConversationDetailSerializer
        return MentorConversationSerializer

    @action(detail=False, methods=["post"])
    def ask(self, request, *args, **kwargs):
        serializer = MentorAskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        period = parse_period(request.data, default_days=DEFAULT_PERIOD_DAYS, max_days=MAX_PERIOD_DAYS)
        conversation_id = serializer.validated_data.get("conversation_id")
        conversation = (
            get_object_or_404(self.get_queryset(), pk=conversation_id) if conversation_id is not None else None
        )
        try:
            turn = ask_mentor(
                business=self.business,
                user=request.user,
                question=serializer.validated_data["question"],
                period=period,
                conversation=conversation,
            )
        except NoBusinessData as exc:
            return Response(
                {
                    "error_code": exc.code,
                    "detail": _("Add sales or expenses first so that the mentor has data to work with."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except AIError as exc:
            return ai_error_response(exc)
        return Response(
            {
                "conversation": MentorConversationSerializer(turn.conversation).data,
                "turn": MentorTurnSerializer(turn).data,
            },
            status=status.HTTP_201_CREATED,
        )
