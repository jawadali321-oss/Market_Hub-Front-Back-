from django.contrib import admin
from .models import CommissionConfig


@admin.register(CommissionConfig)
class CommissionConfigAdmin(admin.ModelAdmin):
    list_display = ['category', 'rate', 'effective_date', 'created_at']
    list_filter = ['category']
    ordering = ['-effective_date']
