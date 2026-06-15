"""Reviews URL configuration."""
from django.urls import path
from . import views

urlpatterns = [
    path("products/<uuid:product_id>/reviews/", views.ProductReviewListCreateView.as_view(), name="product-reviews"),
    path("products/<uuid:product_id>/review-summary/", views.ProductReviewSummaryView.as_view(), name="product-review-summary"),
    path("reviews/<int:review_id>/", views.ReviewDetailView.as_view(), name="review-detail"),
    path("reviews/<int:review_id>/reply/", views.ReviewReplyView.as_view(), name="review-reply"),
    path("reviews/<int:review_id>/vote/", views.ReviewVoteView.as_view(), name="review-vote"),
    path("reviews/<int:review_id>/flag/", views.ReviewFlagView.as_view(), name="review-flag"),
]
