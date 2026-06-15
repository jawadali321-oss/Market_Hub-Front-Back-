"""
MarketHub Stripe Adapter.
Wraps Stripe API calls with circuit breaker.
"""
import logging
import stripe
from django.conf import settings
from .circuit_breaker import get_breaker

stripe.api_key = settings.STRIPE_SECRET_KEY
logger = logging.getLogger(__name__)


def create_payment_intent(amount_cents: int, currency: str, metadata: dict = None):
    def _call():
        return stripe.PaymentIntent.create(
            amount=amount_cents,
            currency=currency.lower(),
            metadata=metadata or {},
        )
    result = get_breaker('stripe').call(_call)
    return {'success': True, 'payment_intent': result}


def create_refund(payment_intent_id: str, amount_cents: int = None):
    def _call():
        kwargs = {'payment_intent': payment_intent_id}
        if amount_cents:
            kwargs['amount'] = amount_cents
        return stripe.Refund.create(**kwargs)
    try:
        result = get_breaker('stripe').call(_call)
        return {'success': True, 'refund': result}
    except Exception as e:
        logger.error(f'Stripe refund failed: {e}')
        return {'success': False, 'error': str(e)}


def create_payout(amount_cents: int, currency: str, destination: str, metadata: dict = None):
    def _call():
        return stripe.Transfer.create(
            amount=amount_cents,
            currency=currency.lower(),
            destination=destination,
            metadata=metadata or {},
        )
    try:
        result = get_breaker('stripe').call(_call)
        return {'success': True, 'transfer': result}
    except Exception as e:
        logger.error(f'Stripe payout failed: {e}')
        return {'success': False, 'error': str(e)}


def verify_webhook(payload: bytes, sig_header: str):
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
        return {'success': True, 'event': event}
    except stripe.error.SignatureVerificationError as e:
        return {'success': False, 'error': str(e)}
    except ValueError as e:
        return {'success': False, 'error': str(e)}


# ---------------------------------------------------------------------------
# Wallet payments (Apple Pay + Google Pay) — FR-PAY-001
# ---------------------------------------------------------------------------
from .apple_google_pay import create_wallet_payment_intent  # noqa: F401 re-exported
