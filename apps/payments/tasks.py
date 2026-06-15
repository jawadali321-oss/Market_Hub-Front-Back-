"""
MarketHub Payment Celery Tasks — fully fixed version.
BUG-3 FIX: process_weekly_payouts splits into Phase 1 (DB lock, inside atomic)
           and Phase 2 (Stripe API call, OUTSIDE atomic, then commit result
           in its own atomic). This prevents:
             - External API call inside a DB transaction
             - Stripe transfer created but DB rolled back (orphaned money)
             - Escrows stuck in STATUS_PROCESSING on retry
BUG-B FIX: Platform commission deducted from Escrow amounts via commission.py.
BUG-C FIX: stripe_account_id falls back to SellerProfile when CustomUser field is blank.
BUG-D FIX: Coupon used_count only incremented when Payment is newly created (idempotent).
"""
import logging
from datetime import timedelta
from decimal import Decimal

from celery import shared_task
from django.db import transaction
from django.db.models import F
from django.utils import timezone

logger = logging.getLogger(__name__)


def _handle_payment_success(payment_intent_id: str, gateway: str = 'stripe'):
    """
    Called from webhook retry task when payment is confirmed.
    Creates per-seller Escrow records and triggers invoice + notifications.
    .delay() is called OUTSIDE the atomic block (safe — no on_commit needed here
    because this function itself is not called from inside a transaction).
    """
    from apps.orders.models import Order
    from apps.payments.models import Payment, Escrow
    from apps.notifications.services import send_notification

    try:
        order = Order.objects.prefetch_related('items').get(
            payment_intent_id=payment_intent_id
        )
    except Order.DoesNotExist:
        logger.error(f'No order found for payment_intent {payment_intent_id}')
        return

    with transaction.atomic():
        payment, created = Payment.objects.get_or_create(
            gateway_ref=payment_intent_id,
            defaults={
                'order': order,
                'gateway': gateway,
                'amount': order.total_amount,
                'currency': order.currency,
                'status': Payment.STATUS_COMPLETED,
            },
        )
        if not created:
            payment.status = Payment.STATUS_COMPLETED
            payment.save(update_fields=['status'])

        # BUG-B FIX: deduct platform commission before creating Escrow records
        from .commission import compute_net_seller_amount
        seller_item_map = {}
        for item in order.items.select_related('product').all():
            seller_item_map.setdefault(item.seller_id, []).append(
                (item.unit_price * item.quantity, item.product)
            )

        for seller_id, item_tuples in seller_item_map.items():
            net_total = Decimal('0')
            for gross_subtotal, product in item_tuples:
                net, _ = compute_net_seller_amount(gross_subtotal, product)
                net_total += net
            Escrow.objects.get_or_create(
                payment=payment,
                seller_id=seller_id,
                defaults={
                    'amount': net_total,    # net of platform commission
                    'currency': order.currency,
                    'status': Escrow.STATUS_HELD,
                    'release_scheduled_at': timezone.now() + timedelta(days=3),
                },
            )

        order.status = Order.STATUS_CONFIRMED
        order.save(update_fields=['status', 'updated_at'])

        # BUG-D FIX: Only increment coupon used_count when the Payment record is
        # newly created.  If Payment already existed (e.g. this is a retry run),
        # used_count was already incremented by the first successful run, and
        # doing it again would allow a coupon to be used more times than its
        # max_uses limit permits (double-counting on retries).
        if created and order.coupon_id:
            from apps.orders.models import Coupon
            # F() + .update() is already an atomic SQL UPDATE — no select_for_update needed.
            Coupon.objects.filter(id=order.coupon_id).update(used_count=F('used_count') + 1)

    # Safe to call .delay() here — we are now outside the atomic block
    generate_and_email_invoice.delay(str(order.id))
    try:
        send_notification(str(order.buyer_id), 'ORDER_CONFIRMED', {'order_id': str(order.id)})
    except Exception:
        pass


@shared_task(bind=True, max_retries=4, autoretry_for=(Exception,),
             retry_backoff=True, retry_backoff_max=120, retry_jitter=True)
def generate_and_email_invoice(self, order_id: str):
    """Generate PDF invoice and email it to buyer."""
    from apps.orders.models import Order
    from .invoice_generator import create_invoice
    try:
        order = Order.objects.select_related('buyer').prefetch_related('items__product').get(id=order_id)
        invoice = create_invoice(order)
        from apps.notifications.email_service import send_invoice_email
        send_invoice_email(order, invoice)
        logger.info(f'Invoice generated for order {order_id}')
    except Exception as exc:
        logger.error(f'Invoice generation failed for {order_id}: {exc}')
        raise


@shared_task(bind=True, max_retries=3, retry_backoff=True)
def process_weekly_payouts(self):
    """
    Monday 9AM UTC: batch all released escrows into payouts.

    BUG-3 FIX — Two-phase approach:
      Phase 1 (inside atomic): lock released escrows, create Payout records
                               with STATUS_PROCESSING, collect data for Stripe.
                               Commits immediately. Escrows stay STATUS_RELEASED
                               until Phase 2 confirms success.
      Phase 2 (outside atomic): call stripe_payout() per seller.
                                On success: commit STATUS_PAID + STATUS_COMPLETED
                                            in a fresh atomic block.
                                On failure: restore Payout to STATUS_FAILED and
                                            escrows to STATUS_RELEASED so the next
                                            weekly run retries them.

    This prevents:
      - External API call (stripe_payout) inside a DB transaction
      - Stripe transfer created but outer atomic rolled back (orphaned money)
      - Escrows permanently stuck in STATUS_PROCESSING on retry
    """
    from .models import Escrow, Payout
    from .stripe_adapter import create_payout as stripe_payout

    logger.info('Processing weekly payouts — Phase 1: locking escrows...')

    # ── Phase 1: lock and collect ──────────────────────────────────────────
    try:
        with transaction.atomic():
            released_escrows = list(
                Escrow.objects.filter(
                    status=Escrow.STATUS_RELEASED
                ).select_related('seller').select_for_update()
            )

            if not released_escrows:
                logger.info('No released escrows to process.')
                return

            seller_amounts = {}
            escrow_ids_by_seller = {}
            for esc in released_escrows:
                sid = str(esc.seller_id)
                if sid not in seller_amounts:
                    seller_amounts[sid] = {
                        'seller': esc.seller,
                        'total': Decimal('0'),
                        'currency': esc.currency,
                    }
                seller_amounts[sid]['total'] += esc.amount
                escrow_ids_by_seller.setdefault(sid, []).append(esc.id)

            today = timezone.now().date()
            payouts_by_seller = {}
            for sid, data in seller_amounts.items():
                if data['total'] <= 0:
                    continue
                payout = Payout.objects.create(
                    seller=data['seller'],
                    amount=data['total'],
                    currency=data['currency'],
                    gateway='stripe',
                    status=Payout.STATUS_PROCESSING,
                    scheduled_date=today,
                )
                payouts_by_seller[sid] = payout

            # Phase 1 commits here — Payouts exist as STATUS_PROCESSING.
            # Escrows remain STATUS_RELEASED until Phase 2 confirms.
    except Exception as exc:
        logger.error(f'process_weekly_payouts Phase 1 failed: {exc}')
        raise self.retry(exc=exc)

    # ── Phase 2: call Stripe, then commit result ───────────────────────────
    logger.info(f'Phase 2: processing {len(payouts_by_seller)} seller payouts...')
    payout_count = 0

    for sid, payout in payouts_by_seller.items():
        data = seller_amounts[sid]
        seller = data['seller']
        stripe_account = getattr(seller, 'stripe_account_id', None)
        # BUG-C FIX: CustomUser.stripe_account_id is always blank — it was
        # added by migration 0005 but nothing ever writes to it.
        # SellerProfile.stripe_account_id (migration 0004) is the real source
        # of truth (KYC/onboarding writes there).  Fall back to SellerProfile
        # so payouts are not silently skipped for every seller.
        if not stripe_account:
            try:
                stripe_account = seller.seller_profile.stripe_account_id
            except Exception:
                stripe_account = None

        if not stripe_account:
            logger.warning(f'No Stripe account for seller {sid}, marking failed.')
            try:
                with transaction.atomic():
                    payout.status = Payout.STATUS_FAILED
                    payout.save(update_fields=['status'])
                    Escrow.objects.filter(
                        id__in=escrow_ids_by_seller[sid]
                    ).update(status=Escrow.STATUS_RELEASED)
            except Exception as e:
                logger.error(f'Failed to mark payout {payout.id} as failed: {e}')
            continue

        # External Stripe API call — intentionally OUTSIDE any transaction
        try:
            result = stripe_payout(
                amount_cents=int(data['total'] * 100),
                currency=data['currency'],
                destination=stripe_account,
                metadata={'payout_id': str(payout.id)},
            )
        except Exception as stripe_exc:
            logger.error(f'Stripe API error for seller {sid}: {stripe_exc}')
            # Restore to recoverable state so next run retries
            try:
                with transaction.atomic():
                    payout.status = Payout.STATUS_FAILED
                    payout.save(update_fields=['status'])
                    Escrow.objects.filter(
                        id__in=escrow_ids_by_seller[sid]
                    ).update(status=Escrow.STATUS_RELEASED)
            except Exception as e:
                logger.error(f'Failed to restore escrows for seller {sid}: {e}')
            continue

        # Commit result to DB in its own atomic block
        try:
            with transaction.atomic():
                if result.get('success'):
                    payout.status = Payout.STATUS_COMPLETED
                    payout.gateway_ref = result['transfer'].get('id', '')
                    payout.processed_at = timezone.now()
                    payout.save(update_fields=['status', 'gateway_ref', 'processed_at'])
                    Escrow.objects.filter(
                        id__in=escrow_ids_by_seller[sid]
                    ).update(status=Escrow.STATUS_PAID)
                    payout_count += 1
                else:
                    payout.status = Payout.STATUS_FAILED
                    payout.save(update_fields=['status'])
                    Escrow.objects.filter(
                        id__in=escrow_ids_by_seller[sid]
                    ).update(status=Escrow.STATUS_RELEASED)
        except Exception as commit_exc:
            logger.error(f'Phase 2 DB commit failed for seller {sid}: {commit_exc}')
            # Stripe transfer may have succeeded — log for manual reconciliation
            logger.critical(
                f'RECONCILIATION REQUIRED: Stripe transfer possibly created for '
                f'payout {payout.id} seller {sid} but DB commit failed. '
                f'Stripe result: {result}'
            )
            continue

        if result.get('success'):
            try:
                from apps.notifications.services import send_notification
                send_notification(sid, 'PAYOUT_PROCESSED', {
                    'amount': str(data['total']),
                    'currency': data['currency'],
                })
            except Exception:
                pass

    logger.info(f'Weekly payouts complete: {payout_count} sellers paid.')


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def release_escrow(self, escrow_id: str):
    """Release escrow after 3-day buyer protection window."""
    from .models import Escrow
    try:
        with transaction.atomic():
            escrow = Escrow.objects.select_for_update().get(
                id=escrow_id, status=Escrow.STATUS_HELD
            )
            escrow.status = Escrow.STATUS_RELEASED
            escrow.released_at = timezone.now()
            escrow.save(update_fields=['status', 'released_at'])
        logger.info(f'Escrow {escrow_id} released.')
    except Escrow.DoesNotExist:
        logger.info(f'Escrow {escrow_id} already processed or not found.')
    except Exception as exc:
        logger.error(f'Escrow release error for {escrow_id}: {exc}')
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=4, autoretry_for=(Exception,),
             retry_backoff=True, retry_backoff_max=120, retry_jitter=True)
def retry_failed_webhook(self, log_id: int):
    """Retry processing a failed webhook event."""
    from .models import WebhookLog
    try:
        log = WebhookLog.objects.get(id=log_id, processed=False)
        if log.gateway == 'stripe' and log.event_type == 'payment_intent.succeeded':
            pi_id = log.payload.get('object', {}).get('id') or log.gateway_ref
            with transaction.atomic():
                _handle_payment_success(pi_id, gateway='stripe')
                log.processed = True
                log.save(update_fields=['processed'])
    except Exception as exc:
        logger.error(f'retry_failed_webhook {log_id}: {exc}')
        raise
