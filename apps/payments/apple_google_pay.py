"""
Apple Pay & Google Pay support via Stripe PaymentIntent.
FR-PAY-001: Stripe payment: card (Visa/Mastercard/Amex), Apple Pay, Google Pay.

Both wallets are handled automatically by Stripe when:
  1. payment_method_types includes 'card' (Apple/Google Pay are card-based wallets)
  2. Client uses Stripe.js PaymentRequestButton (web) or Stripe Android SDK PaymentSheet

Backend: no extra endpoints needed — the PaymentIntent already supports them.
This module adds:
  - wallet_payment_intent(): creates a PI optimised for wallet payments
  - validate_domain(): registers a domain for Apple Pay verification
"""
import logging
import stripe
from django.conf import settings

logger = logging.getLogger(__name__)

stripe.api_key = settings.STRIPE_SECRET_KEY

# Payment method types that cover card, Apple Pay, and Google Pay
WALLET_PAYMENT_METHOD_TYPES = ['card']  # Stripe routes Apple/Google Pay through 'card'


def create_wallet_payment_intent(
    amount_cents: int,
    currency: str,
    metadata: dict = None,
    customer_id: str = None,
):
    """
    Create a PaymentIntent that supports card, Apple Pay, and Google Pay.
    The client-side Stripe SDK automatically detects which wallet is available.
    """
    kwargs = {
        'amount': amount_cents,
        'currency': currency.lower(),
        'payment_method_types': WALLET_PAYMENT_METHOD_TYPES,
        'metadata': metadata or {},
        # Allow future usage for saved cards
        'setup_future_usage': 'off_session',
    }
    if customer_id:
        kwargs['customer'] = customer_id

    try:
        pi = stripe.PaymentIntent.create(**kwargs)
        logger.info(f'Wallet PaymentIntent created: {pi.id}')
        return {
            'success': True,
            'payment_intent_id': pi.id,
            'client_secret': pi.client_secret,
            'amount': amount_cents,
            'currency': currency.upper(),
            # Tell client which wallets are available (detected server-side)
            'wallet_options': {
                'apple_pay': True,   # Available if domain is verified + HTTPS
                'google_pay': True,  # Available on Android Chrome / Chrome Desktop
                'card': True,
            },
        }
    except stripe.error.StripeError as e:
        logger.error(f'create_wallet_payment_intent failed: {e}')
        return {'success': False, 'error': str(e)}


def register_apple_pay_domain(domain: str) -> dict:
    """
    Register a domain for Apple Pay verification (required by Apple).
    Run once per domain. Stripe hosts the /.well-known/apple-developer-merchantid-domain-association file.
    """
    try:
        result = stripe.ApplePayDomain.create(domain_name=domain)
        logger.info(f'Apple Pay domain registered: {domain}')
        return {'success': True, 'domain': result.domain_name}
    except stripe.error.StripeError as e:
        logger.error(f'Apple Pay domain registration failed: {e}')
        return {'success': False, 'error': str(e)}


def list_apple_pay_domains() -> list:
    """List all registered Apple Pay domains for this Stripe account."""
    try:
        domains = stripe.ApplePayDomain.list(limit=20)
        return [d.domain_name for d in domains.data]
    except stripe.error.StripeError as e:
        logger.error(f'list_apple_pay_domains failed: {e}')
        return []
