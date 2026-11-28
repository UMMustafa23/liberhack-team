"""
Review Intelligence: повтарящи се оплаквания и положителни теми в отзивите.

Статистиката (брой, средна оценка, разпределение 1–5) се изчислява тук, а
моделът само групира текстовете по теми. За всяка тема той връща id-тата на
отзивите; броят на споменаванията (mention_count) се изчислява от тях, а
id, което не е подадено, е грешка (ai_ungrounded_response).

На модела отиват само id, оценка, дата и текст (след махане на личните данни).
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Avg, Count

from apps.ai_engine.models import AIAnalysis
from apps.reviews.models import Review
from services.ai.errors import AIUngroundedResponse
from services.ai.runner import run_analysis
from services.ai.schemas import ReviewAnalysis
from services.analytics.numbers import PERCENT_FINE
from services.analytics.periods import Period

# Колко отзива с текст и колко символа от всеки се подават на модела.
MAX_REVIEWS = 200
MAX_TEXT_LENGTH = 1000
# Под този брой отзиви с текст анализ не се прави.
MIN_REVIEWS_WITH_TEXT = 3

TASK = (
    "Анализирай отзивите на клиентите. Намери повтарящите се положителни теми (positive_themes) "
    "и оплакванията (complaints), подредени от най-честите към най-редките. За всяка тема посочи "
    "в review_ids id-тата на отзивите, в които се среща; използвай само id от входа. За всяко "
    "оплакване дай severity и конкретна посока за подобрение (suggested_action). Не споменавай "
    "имена, контакти или други лични данни на хора и не цитирай отзивите дословно. "
    "Не пиши брой споменавания или проценти — те се изчисляват отделно."
)


class NotEnoughReviews(Exception):
    code = "not_enough_reviews"

    def __init__(self, found: int):
        super().__init__(self.code)
        self.found = found


def build_snapshot(business, period: Period) -> dict:
    reviews = Review.objects.filter(
        business=business, review_date__gte=period.date_from, review_date__lte=period.date_to
    )
    stats = reviews.aggregate(count=Count("id"), average=Avg("rating"))
    by_rating = dict(reviews.order_by().values("rating").annotate(n=Count("id")).values_list("rating", "n"))
    with_text = reviews.exclude(review_text__regex=r"^\s*$").order_by("-review_date", "-id")
    texts_count = with_text.count()
    if texts_count < MIN_REVIEWS_WITH_TEXT:
        raise NotEnoughReviews(texts_count)

    selected = list(with_text.values("id", "rating", "review_date", "review_text")[:MAX_REVIEWS])
    metrics = {
        "reviews_count": stats["count"],
        "reviews_with_text": texts_count,
        "reviews_analyzed": len(selected),
        "average_rating": str(Decimal(str(stats["average"])).quantize(PERCENT_FINE, rounding=ROUND_HALF_UP)),
        **{f"rating_{stars}_count": by_rating.get(stars, 0) for stars in range(1, 6)},
    }
    return {
        "period": period.as_dict(),
        "metrics": metrics,
        "reviews": [
            {
                "id": row["id"],
                "rating": row["rating"],
                "date": row["review_date"],
                "text": row["review_text"].strip()[:MAX_TEXT_LENGTH],
            }
            for row in selected
        ],
    }


def attach_mention_counts(result: dict, snapshot: dict) -> dict:
    """Проверява id-тата в отговора и добавя mention_count към всяка тема."""
    known = {review["id"] for review in snapshot["reviews"]}
    unknown = set()
    for group in ("positive_themes", "complaints"):
        for theme in result[group]:
            review_ids = list(dict.fromkeys(theme["review_ids"]))
            unknown.update(rid for rid in review_ids if rid not in known)
            theme["review_ids"] = review_ids
            theme["mention_count"] = len(review_ids)
    if unknown:
        raise AIUngroundedResponse("unknown_review_ids", details={"unknown_review_ids": sorted(unknown)})
    return result


def analyze_reviews(*, business, user, period: Period) -> AIAnalysis:
    """NotEnoughReviews — без извикване на модела; останалите грешки — както в run_analysis."""
    return run_analysis(
        business=business,
        user=user,
        analysis_type=AIAnalysis.Type.REVIEW_ANALYSIS,
        task=TASK,
        snapshot=build_snapshot(business, period),
        schema=ReviewAnalysis,
        postprocess=attach_mention_counts,
    )
