"""
MarketHub Seller Models.
CommissionConfig: per-category commission rates set by admin.
"""
from django.db import models


class CommissionConfig(models.Model):
    """Platform commission rate per category, with effective date."""
    category = models.ForeignKey(
        'products.Category',
        on_delete=models.CASCADE,
        related_name='commission_configs'
    )
    rate = models.DecimalField(max_digits=5, decimal_places=2, help_text='Percentage, e.g. 10.00')
    effective_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Commission Config'
        ordering = ['-effective_date']

    def __str__(self):
        return f'{self.category} @ {self.rate}% from {self.effective_date}'
