"""
Система за препоръки.

    показатели (services/analytics) → сигнали (services/recommendations/signals.py) →
    LLM обяснява сигналите → проверка → записи в Recommendation

Приоритетът и категорията на препоръката не идват от модела: това са най-високата
важност и категорията на най-важния от сигналите ѝ (signal_ids). evidence се
попълва на сървъра с реалните стойности от snapshot. Непознат signal_id е грешка
ai_ungrounded_response.

Без сигнали LLM не се извиква. При всяка успешна генерация (и при липса на
сигнали) неразгледаните препоръки (status=new) стават superseded.
"""
from django.db import transaction
from django.utils import timezone

from apps.ai_engine.models import AIAnalysis
from apps.expenses.models import Expense
from apps.recommendations.models import PRIORITY_RANK, Recommendation, RecommendationPriority
from apps.sales.models import Sale
from services.ai.errors import AIUngroundedResponse
from services.ai.mentor import NoBusinessData, flat_metrics
from services.ai.runner import run_analysis
from services.ai.schemas import RecommendationSet
from services.analytics.health import health_score
from services.analytics.metrics import overview
from services.analytics.periods import Period
from services.analytics.pricing import pricing_overview
from services.recommendations.signals import collect_signals

TASK = (
    "Ти си бизнес консултант на малък бизнес. В signals са проблемите, намерени при анализа на "
    "данните. Напиши до 5 препоръки, от най-важните към по-маловажните. Всяка препоръка трябва да "
    "решава един или няколко сигнала (signal_ids, само id от signals) и да се основава на metrics "
    "(metric_keys) и на details на сигналите. Дай кратко обяснение защо е важно, 1–5 конкретни "
    "стъпки (action_steps) и очаквания ефект с думи (expected_impact). Не изчислявай нови числа "
    "(суми, разлики, прогнози) и не обещавай конкретен резултат в пари или проценти. Възможна "
    "причина, която не следва пряко от данните, е хипотеза (is_hypothesis=true). Не споменавай "
    "имена или контакти на хора. Ако за по-сигурна препоръка липсват данни, посочи ги в data_gaps."
)


class NoSignals(Exception):
    """Не е намерен проблем: LLM не се извиква."""

    code = "no_signals"


def build_snapshot(business, period: Period) -> dict:
    if not (Sale.objects.filter(business=business).exists() or Expense.objects.filter(business=business).exists()):
        raise NoBusinessData()

    summary = overview(business, period)
    health = health_score(business, period)
    pricing = pricing_overview(business, period)
    metrics = flat_metrics(summary, health)
    signals = collect_signals(business, summary=summary, health=health, pricing=pricing, metrics=metrics)
    return {
        "business": {"category": business.category, "currency": business.currency},
        "period": summary["period"],
        "previous_period": summary["previous_period"],
        "metrics": metrics,
        "signals": signals,
        "data_warnings": summary["data_completeness"]["warnings"],
    }


def attach_evidence(result: dict, snapshot: dict) -> dict:
    """Проверява signal_ids и добавя priority, category и evidence към всяка препоръка."""
    signals = {signal["id"]: signal for signal in snapshot["signals"]}
    unknown = set()
    for item in result["recommendations"]:
        item["signal_ids"] = list(dict.fromkeys(item["signal_ids"]))
        item["metric_keys"] = list(dict.fromkeys(item["metric_keys"]))
        unknown.update(sid for sid in item["signal_ids"] if sid not in signals)
        if unknown:
            continue
        used = sorted(
            (signals[sid] for sid in item["signal_ids"]),
            key=lambda signal: PRIORITY_RANK[RecommendationPriority(signal["severity"])],
        )
        item["priority"] = used[0]["severity"]
        item["category"] = used[0]["category"]
        item["evidence"] = {
            "metrics": {key: snapshot["metrics"][key] for key in item["metric_keys"]},
            "signals": used,
        }
    if unknown:
        raise AIUngroundedResponse("unknown_signal_ids", details={"unknown_signal_ids": sorted(unknown)})
    result["recommendations"].sort(key=lambda item: PRIORITY_RANK[RecommendationPriority(item["priority"])])
    return result


def _supersede_new(business) -> None:
    Recommendation.objects.filter(business=business, status=Recommendation.Status.NEW).update(
        status=Recommendation.Status.SUPERSEDED, status_changed_at=timezone.now(), status_changed_by=None
    )


def generate_recommendations(*, business, user, period: Period) -> tuple[AIAnalysis, list[Recommendation]]:
    """
    NoBusinessData и NoSignals — без извикване на модела (при NoSignals старите
    new препоръки все пак стават superseded); останалите грешки — както в run_analysis.
    """
    snapshot = build_snapshot(business, period)
    if not snapshot["signals"]:
        _supersede_new(business)
        raise NoSignals()

    analysis = run_analysis(
        business=business,
        user=user,
        analysis_type=AIAnalysis.Type.RECOMMENDATIONS,
        task=TASK,
        snapshot=snapshot,
        schema=RecommendationSet,
        postprocess=attach_evidence,
    )
    with transaction.atomic():
        _supersede_new(business)
        recommendations = Recommendation.objects.bulk_create(
            [
                Recommendation(
                    business=business,
                    analysis=analysis,
                    category=item["category"],
                    priority=item["priority"],
                    title=item["title"],
                    explanation=item["explanation"],
                    action_steps=item["action_steps"],
                    expected_impact=item["expected_impact"],
                    evidence=item["evidence"],
                    confidence=item["confidence"],
                    is_hypothesis=item["is_hypothesis"],
                    period_start=period.date_from,
                    period_end=period.date_to,
                )
                for item in analysis.result["recommendations"]
            ]
        )
    return analysis, recommendations
