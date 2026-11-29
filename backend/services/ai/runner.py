"""
Единна точка за AI анализ:

    данни → лимит → махане на лични данни → prompt → LLM → JSON →
    Pydantic схема → проверка за измислени числа → запис в AIAnalysis

Финансовите показатели се изчисляват преди това от services/analytics;
моделът само ги обяснява.
"""
import json
import logging

from django.conf import settings
from pydantic import ValidationError

from apps.ai_engine.models import AIAnalysis
from services.ai.client import get_client
from services.ai.errors import AIError, AIInvalidResponse, AIProviderError, AIRateLimitExceeded
from services.ai.prompts.base import build_messages
from services.ai.rate_limit import check_rate_limit
from services.ai.schemas.base import AIResult
from services.ai.validators import check_grounding, redact

logger = logging.getLogger(__name__)


def _parse(content: str, schema: type[AIResult]) -> dict:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        raise AIInvalidResponse("invalid_json") from None
    try:
        return schema.model_validate(data).model_dump(mode="json")
    except ValidationError as exc:
        # Само пътя и вида на грешката — без входните стойности.
        details = [{"loc": list(err["loc"]), "type": err["type"]} for err in exc.errors()[:20]]
        raise AIInvalidResponse("schema_mismatch", details=details) from None


def run_analysis(
    *,
    business,
    user,
    analysis_type: str,
    task: str,
    snapshot: dict,
    schema: type[AIResult],
    postprocess=None,
    conversation=None,
) -> AIAnalysis:
    """
    Изпълнява анализа и връща успешния AIAnalysis.
    При грешка записва неуспешен AIAnalysis (exc.analysis) и вдига AIError.
    При надвишен лимит нищо не се записва.

    snapshot["metrics"] (dict) съдържа показателите, които моделът може да цитира.
    postprocess(result, snapshot) -> dict — допълнителна проверка/обработка на
    резултата за конкретния вид анализ; може да вдигне AIError.
    conversation — беседата на AI Mentor (само за analysis_type=mentor).
    """
    user_id = user.pk if user is not None and user.is_authenticated else None
    check_rate_limit(business_id=business.pk, user_id=user_id)

    clean_snapshot = redact(json.loads(json.dumps(snapshot, default=str)))
    metric_keys = set((clean_snapshot.get("metrics") or {}).keys())
    record = AIAnalysis(
        business=business,
        created_by_id=user_id,
        conversation=conversation,
        analysis_type=analysis_type,
        input_snapshot=clean_snapshot,
        provider=settings.LLM_PROVIDER,
        model_name=settings.LLM_MODEL if settings.LLM_PROVIDER != "fake" else "fake",
    )

    try:
        client = get_client(default_response=schema.example())
        messages = build_messages(task=task, snapshot=clean_snapshot, json_schema=schema.model_json_schema())
        response = client.complete_json(messages, max_output_tokens=settings.LLM_MAX_OUTPUT_TOKENS)
        record.model_name = response.model[:100]
        record.input_tokens = response.input_tokens
        record.output_tokens = response.output_tokens
        record.duration_ms = response.duration_ms
        result = _parse(response.content, schema)
        check_grounding(result, clean_snapshot, metric_keys=metric_keys)
        if postprocess is not None:
            result = postprocess(result, clean_snapshot)
    except AIRateLimitExceeded:
        raise
    except AIError as exc:
        record.status = AIAnalysis.Status.FAILED
        record.error_code = exc.code
        record.error_details = exc.details
        # Причината при грешка от доставчика (incomplete_response, empty_response,
        # "APITimeoutError", "... (HTTP 429)") — без данни от заявката (вж. client.py).
        if isinstance(exc, AIProviderError) and exc.details is None:
            record.error_details = {"reason": str(exc)}
        record.save()
        exc.analysis = record
        logger.warning("AI analysis %s failed: %s", record.pk, exc.code)
        raise

    record.status = AIAnalysis.Status.SUCCESS
    record.result = result
    record.save()
    return record
