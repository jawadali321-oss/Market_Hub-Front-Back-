"""Admin Panel Models: PromoBanner, Dispute."""
from django.db import models
from django.conf import settings


class PromoBanner(models.Model):
    ACTION_TYPES = [
        ('category',     'Category Page'),
        ('sale',         'Sale Products'),
        ('new_arrivals', 'New Arrivals'),
        ('search',       'Search Results'),
        ('product',      'Product Detail'),
        ('screen',       'App Screen'),
        ('url',          'External URL'),
        ('none',         'No Action'),
    ]
    title         = models.CharField(max_length=200)
    subtitle      = models.CharField(max_length=300, blank=True)
    badge         = models.CharField(max_length=50, blank=True, help_text='e.g. HOT, NEW, 50% OFF')
    image_url     = models.URLField()
    action_type   = models.CharField(max_length=20, choices=ACTION_TYPES, default='none')
    action_value  = models.CharField(max_length=500, blank=True, help_text='category slug / product id / search query / screen name / url')
    display_order = models.IntegerField(default=0)
    is_active     = models.BooleanField(default=True)
    starts_at     = models.DateTimeField(null=True, blank=True)
    ends_at       = models.DateTimeField(null=True, blank=True)
    variant       = models.CharField(max_length=1, default='A')
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Promo Banner'
        ordering = ['display_order', '-created_at']

    def __str__(self):
        return f'{self.title} [{self.action_type}]'


class Dispute(models.Model):
    STATUS_OPEN     = 'open'
    STATUS_RESOLVED = 'resolved'
    STATUS_CLOSED   = 'closed'
    STATUS_CHOICES = [
        (STATUS_OPEN,     'Open'),
        (STATUS_RESOLVED, 'Resolved'),
        (STATUS_CLOSED,   'Closed'),
    ]
    order         = models.ForeignKey('orders.Order', on_delete=models.PROTECT, related_name='disputes')
    raised_by     = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='disputes_raised')
    reason        = models.TextField()
    evidence_urls = models.JSONField(default=list)
    status        = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN)
    admin_notes   = models.TextField(blank=True)
    resolved_at   = models.DateTimeField(null=True, blank=True)
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Dispute'
        ordering = ['-created_at']

    def __str__(self):
        return f'Dispute #{self.id} [{self.status}]'
