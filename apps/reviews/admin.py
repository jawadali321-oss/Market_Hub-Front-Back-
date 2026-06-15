"""Django admin for Reviews."""
from django.contrib import admin
from .models import Review, ReviewVote


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('id', 'product', 'buyer', 'rating', 'is_flagged', 'helpful_count', 'created_at')
    list_filter = ('rating', 'is_flagged')
    search_fields = ('body', 'buyer__email', 'product__title')
    readonly_fields = ('created_at', 'updated_at')
    actions = ['approve_reviews', 'remove_reviews']

    def approve_reviews(self, request, queryset):
        queryset.update(is_flagged=False)
    approve_reviews.short_description = 'Approve selected reviews'

    def remove_reviews(self, request, queryset):
        queryset.delete()
    remove_reviews.short_description = 'Remove selected reviews'


@admin.register(ReviewVote)
class ReviewVoteAdmin(admin.ModelAdmin):
    list_display = ('id', 'review', 'user', 'is_helpful')
