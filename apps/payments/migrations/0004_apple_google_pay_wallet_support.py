"""
Migration: No schema changes needed for Apple Pay / Google Pay.
Stripe handles both via the existing Payment and PaymentIntent fields.
This migration documents the feature addition for audit trail purposes.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0003_rename_payments_pa_gateway_idx_payments_pa_gateway_fb31b8_idx_and_more'),
    ]

    operations = [
        # Apple Pay / Google Pay work via Stripe PaymentIntent 'card' payment method type.
        # No additional DB columns required — the existing Payment.metadata JSONField
        # stores wallet_type ('apple_pay' | 'google_pay' | 'card') from Stripe webhook data.
        migrations.RunSQL(sql='SELECT 1;', reverse_sql='SELECT 1;'),
    ]
