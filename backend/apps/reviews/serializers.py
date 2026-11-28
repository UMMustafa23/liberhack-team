from rest_framework import serializers

from apps.reviews.models import Review


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = ("id", "rating", "review_text", "review_date", "source", "created_at", "updated_at")
        # source: при ръчно въвеждане винаги "manual".
        read_only_fields = ("id", "source", "created_at", "updated_at")
