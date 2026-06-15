"""
MarketHub Payment URLs.
Webhooks, invoices, payouts, and FR-BUY-012 saved payment methods.
"""
from django.urls import path
from .views import StripeWebhookView, PayPalWebhookView, PayoutListView, OrderInvoiceView
from .payment_methods_views import (
    SavedPaymentMethodListView,
    SavedPaymentMethodDetailView,
)

from .views import StripeConfirmView
from .views import StripeConfirmView
urlpatterns = [
    path("payments/stripe/confirm/", StripeConfirmView.as_view(), name="stripe-confirm"),
    path('payments/stripe/confirm/', StripeConfirmView.as_view(), name="stripe-confirm"),
    # Webhooks
    path('payments/webhook/stripe/', StripeWebhookView.as_view(), name='stripe-webhook'),
    path('payments/webhook/paypal/', PayPalWebhookView.as_view(), name='paypal-webhook'),

    # Payout history
    path('seller/payouts/', PayoutListView.as_view(), name='seller-payouts'),

    # Invoice PDF
    path('orders/<uuid:order_id>/invoice/', OrderInvoiceView.as_view(), name='order-invoice'),

    # FR-BUY-012: Saved payment methods (Stripe tokenised)
    path('payments/methods/', SavedPaymentMethodListView.as_view(), name='payment-methods'),
    path('payments/methods/<uuid:pk>/', SavedPaymentMethodDetailView.as_view(), name='payment-method-detail'),
    path('payments/methods/<uuid:pk>/default/', SavedPaymentMethodDetailView.as_view(), name='payment-method-default'),
]
