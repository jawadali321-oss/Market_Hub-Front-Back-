"""MarketHub Review Models."""
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone


class Review(models.Model):
    product = models.ForeignKey(
        "products.Product", on_delete=models.CASCADE, related_name="reviews"
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews"
    )
    order = models.ForeignKey(
        "orders.Order", on_delete=models.CASCADE, related_name="reviews"
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    quality_rating = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    delivery_rating = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    seller_rating = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    body = models.TextField(blank=True)
    photo_urls = models.JSONField(default=list)
    video_url = models.URLField(blank=True, default="")
    tags = models.JSONField(default=list)
    seller_reply = models.TextField(blank=True)
    reply_created_at = models.DateTimeField(null=True, blank=True)
    is_flagged = models.BooleanField(default=False, db_index=True)
    flag_count = models.PositiveSmallIntegerField(default=0)
    helpful_count = models.PositiveIntegerField(default=0)
    not_helpful_count = models.PositiveIntegerField(default=0)
    sentiment_score = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("product", "buyer", "order")]
        indexes = [
            models.Index(fields=["product", "is_flagged"]),
            models.Index(fields=["buyer"]),
            models.Index(fields=["product", "-helpful_count"]),
            models.Index(fields=["product", "-created_at"]),
        ]

    def __str__(self):
        return f"Review by {self.buyer.email} on {self.product.title} [{self.rating}★]"

    @property
    def is_verified_purchase(self):
        return self.order is not None

    @property
    def can_edit(self):
        from django.utils import timezone
        import datetime
        return (timezone.now() - self.created_at) < datetime.timedelta(hours=24)

    @property
    def masked_buyer_name(self):
        name = self.buyer.display_name or self.buyer.email.split("@")[0]
        if len(name) <= 2:
            return name + "***"
        return name[:2] + "***" + name[-1:]


class ReviewVote(models.Model):
    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name="votes")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_votes"
    )
    is_helpful = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("review", "user")]


class ReviewFlag(models.Model):
    REASON_CHOICES = [
        ("spam", "Spam"),
        ("fake", "Fake review"),
        ("offensive", "Offensive content"),
        ("irrelevant", "Irrelevant"),
        ("other", "Other"),
    ]
    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name="flags")
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_flags"
    )
    reason = models.CharField(max_length=20, choices=REASON_CHOICES, default="other")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("review", "reporter")]


class ProductReviewSummary(models.Model):
    product = models.OneToOneField(
        "products.Product", on_delete=models.CASCADE, related_name="review_summary"
    )
    ai_summary = models.TextField(blank=True)
    avg_rating = models.FloatField(default=0)
    avg_quality = models.FloatField(default=0)
    avg_delivery = models.FloatField(default=0)
    avg_seller = models.FloatField(default=0)
    total_reviews = models.IntegerField(default=0)
    star_breakdown = models.JSONField(default=dict)
    photo_count = models.IntegerField(default=0)
    video_count = models.IntegerField(default=0)
    generated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Summary for {self.product.title}"
