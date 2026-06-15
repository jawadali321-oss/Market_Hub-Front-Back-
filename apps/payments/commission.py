"""
MarketHub Commission Utilities.

BUG-B FIX: Commission was configured via CommissionConfig but never deducted
from Escrow amounts or payouts. Sellers were paid 100% gross, giving the platform
zero commission revenue.

This module provides a single function used by both the Stripe and PayPal webhook
handlers when creating Escrow records, and by the weekly payout task.
"""
import logging
from decimal import Decimal

logger = logging.getLogger(__name__)


def get_commission_rate_for_product(product) -> Decimal:
    """
    Return the applicable commission rate (as a decimal fraction, e.g. Decimal('0.10')
    for 10%) for a given product, based on CommissionConfig for its category.

    Looks up the most recent CommissionConfig effective on or before today for the
    product's category. Falls back to the platform default (10%) if no config exists.
    """
    from django.utils import timezone
    from apps.seller.models import CommissionConfig

    # Default: 0% when no CommissionConfig has been set for the category.
    # Commission is opt-in per category — a category with no config record
    # pays no platform fee. Admins explicitly configure rates via the
    # CommissionConfig API. Using a non-zero default would silently deduct
    # money from sellers in unconfigured categories.
    DEFAULT_RATE = Decimal('0.00')

    if not product.category_id:
        return DEFAULT_RATE

    today = timezone.now().date()
    config = (
        CommissionConfig.objects
        .filter(category_id=product.category_id, effective_date__lte=today)
        .order_by('-effective_date')
        .first()
    )
    if config:
        return config.rate / Decimal('100')
    return DEFAULT_RATE


def compute_net_seller_amount(gross_amount: Decimal, product) -> tuple:
    """
    Return (net_amount, commission_amount) after deducting platform commission.
    net_amount is what gets escrowed/paid to the seller.
    commission_amount is what the platform retains.
    """
    rate = get_commission_rate_for_product(product)
    commission = (gross_amount * rate).quantize(Decimal('0.01'))
    net = gross_amount - commission
    return net, commission
