from rest_framework import serializers

from apps.reviews.models import Review


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = (
            "id", "rating", "review_text", "review_date", "source", "import_batch", "created_at", "updated_at",
        )
        # source/import_batch: при ръчно въвеждане винаги "manual"/null.
        read_only_fields = ("id", "source", "import_batch", "created_at", "updated_at")
