from django.contrib import admin
from .models import PromoBanner, Dispute


@admin.register(PromoBanner)
class PromoBannerAdmin(admin.ModelAdmin):
    list_display = ['title', 'variant', 'is_active', 'starts_at', 'ends_at']
    list_filter  = ['is_active', 'variant']


@admin.register(Dispute)
class DisputeAdmin(admin.ModelAdmin):
    list_display = ['id', 'order', 'raised_by', 'status', 'created_at']
    list_filter  = ['status']
    search_fields = ['order__id', 'raised_by__email']
