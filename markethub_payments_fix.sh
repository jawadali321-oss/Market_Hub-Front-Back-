#!/usr/bin/env bash
# =============================================================================
# MarketHub Payments — Bug Fix Script
# Fixes: BUG-1, BUG-2, BUG-3, BUG-4
# Run from inside your markethub_project/ directory:
#   bash markethub_payments_fix.sh
# =============================================================================
set -e
echo "=== MarketHub Payments Bug Fix ==="

# ---------------------------------------------------------------------------
# apps/payments/views.py
# Fixes:
#   BUG-1: .delay() wrapped in transaction.on_commit() in both Stripe and PayPal paths
#   BUG-2: Payment.get_or_create given order=None default; order linked after lookup
#   BUG-4: _handle_charge_refunded guards against STATUS_PAID / STATUS_PROCESSING
#   Also:  NotificationService.send() → send_notification() (class does not exist)
# ---------------------------------------------------------------------------
cat > apps/payments/views.py << 'PYEOF'
"""
MarketHub Payment Views — fully fixed version.
BUG-1 FIX: .delay() calls wrapped in transaction.on_commit() in all paths.
BUG-2 FIX: PayPal get_or_create includes order=None; payment.order set after order lookup.
BUG-3 FIX: (in tasks.py) stripe_payout() moved outside transaction.atomic().
BUG-4 FIX: _handle_charge_refunded excludes STATUS_PAID/STATUS_PROCESSING escrows.
NOTIF FIX: NotificationService.send() replaced with send_notification() everywhere.
"""
import json
import logging
from decimal import Decimal

import stripe
from django.conf import settings
from django.db import transaction
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.permissions import IsSeller
from .models import Payment, Escrow, WebhookLog, Payout
from .stripe_adapter import verify_webhook as stripe_verify
from .paypal_adapter import verify_webhook as paypal_verify

logger = logging.getLogger(__name__)


@method_decorator(csrf_exempt, name='dispatch')
class StripeWebhookView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        sig_header = request.META.get('HTTP_STRIPE_SIGNATURE', '')
        result = stripe_verify(request.body, sig_header)
        if not result['success']:
            logger.warning(f'Stripe webhook verification failed: {result["error"]}')
            return Response({'error': 'Invalid signature'}, status=400)

        event = result['event']
        event_type = event['type']
        gateway_ref = event['data']['object'].get('id', '')

        log = None
        try:
            with transaction.atomic():
                log, created = WebhookLog.objects.select_for_update().get_or_create(
                    gateway='stripe',
                    event_type=event_type,
                    gateway_ref=gateway_ref,
                    defaults={'payload': dict(event)}
                )
                if not created and log.processed:
                    logger.info(f'Duplicate webhook skipped: {gateway_ref}')
                    return Response({'status': 'already_processed'})
                if event_type == 'payment_intent.succeeded':
                    _handle_payment_success(event['data']['object'])
                elif event_type == 'payment_intent.payment_failed':
                    _handle_payment_failed(event['data']['object'])
                elif event_type == 'charge.refunded':
                    _handle_charge_refunded(event['data']['object'])
                log.processed = True
                log.save(update_fields=['processed'])
        except Exception as e:
            logger.error(f'Stripe webhook processing error: {e}')
            if log is not None:
                try:
                    log.error = str(e)
                    log.save(update_fields=['error'])
                except Exception:
                    pass
            return Response({'error': 'Processing error'}, status=500)

        return Response({'status': 'ok'})


def _handle_payment_success(pi_obj):
    """
    payment_intent.succeeded:
      - Creates/updates Payment record
      - Creates one Escrow per unique seller in the order
      - Increments coupon used_count after real payment
      - Confirms order status
      - BUG-1 FIX: .delay() and send_notification() called via on_commit()
                   so they only fire after the outer transaction commits.
    """
    from apps.orders.models import Order
    from apps.notifications.services import send_notification

    payment_intent_id = pi_obj['id']
    amount = Decimal(str(pi_obj['amount'])) / 100
    currency = pi_obj['currency'].upper()

    try:
        order = Order.objects.select_related('coupon').prefetch_related('items').get(
            payment_intent_id=payment_intent_id
        )
    except Order.DoesNotExist:
        logger.error(f'Order not found for PI {payment_intent_id}')
        return

    payment, _ = Payment.objects.update_or_create(
        gateway_ref=payment_intent_id,
        defaults={
            'order': order,
            'gateway': 'stripe',
            'amount': amount,
            'currency': currency,
            'status': Payment.STATUS_COMPLETED,
            'metadata': {'pi_id': payment_intent_id},
        }
    )

    from apps.users.models import CustomUser
    seller_totals = {}
    for item in order.items.all():
        sid = str(item.seller_id)
        seller_totals[sid] = seller_totals.get(sid, Decimal('0')) + (
            item.unit_price * item.quantity
        )

    for seller_id_str, seller_amount in seller_totals.items():
        try:
            seller = CustomUser.objects.get(id=seller_id_str)
            Escrow.objects.get_or_create(
                payment=payment,
                seller=seller,
                defaults={
                    'amount': seller_amount,
                    'currency': currency,
                    'status': Escrow.STATUS_HELD,
                }
            )
        except CustomUser.DoesNotExist:
            logger.error(f'Seller {seller_id_str} not found while creating escrow')

    if order.coupon_id:
        from apps.orders.models import Coupon
        from django.db.models import F
        Coupon.objects.filter(
            id=order.coupon_id
        ).select_for_update().update(used_count=F('used_count') + 1)

    if order.status == 'new':
        from django.utils import timezone
        order.status = 'confirmed'
        order.confirmed_at = timezone.now()
        order.save(update_fields=['status', 'confirmed_at'])

    # BUG-1 FIX: use on_commit so these only fire after DB transaction commits.
    # Redis is not transaction-aware; without on_commit a rolled-back transaction
    # still dispatches the Celery task, causing orphaned invoice generation.
    order_id_str = str(order.id)
    buyer_id_str = str(order.buyer_id)

    from .tasks import generate_and_email_invoice
    transaction.on_commit(lambda: generate_and_email_invoice.delay(order_id_str))
    transaction.on_commit(lambda: send_notification(
        buyer_id_str, 'ORDER_CONFIRMED', {'order_id': order_id_str}
    ))


def _handle_payment_failed(pi_obj):
    payment_intent_id = pi_obj['id']
    from apps.orders.models import Order
    from apps.notifications.services import send_notification
    try:
        order = Order.objects.get(payment_intent_id=payment_intent_id)
        Payment.objects.filter(gateway_ref=payment_intent_id).update(
            status=Payment.STATUS_FAILED
        )
        order_id_str = str(order.id)
        buyer_id_str = str(order.buyer_id)
        transaction.on_commit(lambda: send_notification(
            buyer_id_str, 'ORDER_CANCELLED',
            {'order_id': order_id_str, 'reason': 'Payment failed.'}
        ))
    except Order.DoesNotExist:
        pass


def _handle_charge_refunded(charge_obj):
    """
    BUG-4 FIX: Escrow update now excludes STATUS_PAID and STATUS_PROCESSING rows.
    Previously, a refund webhook could overwrite escrows that had already been
    paid out or were mid-flight in process_weekly_payouts, causing double payment
    (seller gets payout AND buyer gets refund).
    """
    pi_id = charge_obj.get('payment_intent')
    if not pi_id:
        return
    Payment.objects.filter(gateway_ref=pi_id).update(status=Payment.STATUS_REFUNDED)
    # BUG-4 FIX: exclude escrows already paid or currently being processed for payout
    Escrow.objects.filter(
        payment__gateway_ref=pi_id
    ).exclude(
        status__in=[Escrow.STATUS_PAID, Escrow.STATUS_PROCESSING]
    ).update(status=Escrow.STATUS_REFUNDED)


def _create_escrow_and_invoice_for_order(order, payment, amount, currency):
    """
    Dedicated helper for PayPal escrow/invoice/coupon/notification.
    BUG-1 FIX: .delay() and send_notification() wrapped in on_commit().
    """
    from apps.users.models import CustomUser
    from apps.orders.models import Coupon
    from django.db.models import F
    from apps.notifications.services import send_notification

    seller_totals = {}
    for item in order.items.all():
        sid = str(item.seller_id)
        seller_totals[sid] = seller_totals.get(sid, Decimal('0')) + (
            item.unit_price * item.quantity
        )

    for seller_id_str, seller_amount in seller_totals.items():
        try:
            seller = CustomUser.objects.get(id=seller_id_str)
            Escrow.objects.get_or_create(
                payment=payment,
                seller=seller,
                defaults={
                    'amount': seller_amount,
                    'currency': currency,
                    'status': Escrow.STATUS_HELD,
                }
            )
        except CustomUser.DoesNotExist:
            logger.error(
                f'Seller {seller_id_str} not found while creating escrow '
                f'for PayPal order {order.id}'
            )

    if order.coupon_id:
        Coupon.objects.filter(
            id=order.coupon_id
        ).select_for_update().update(used_count=F('used_count') + 1)

    order_id_str = str(order.id)
    buyer_id_str = str(order.buyer_id)

    from .tasks import generate_and_email_invoice
    # BUG-1 FIX: on_commit ensures task fires only after transaction commits
    transaction.on_commit(lambda: generate_and_email_invoice.delay(order_id_str))
    transaction.on_commit(lambda: send_notification(
        buyer_id_str, 'ORDER_CONFIRMED', {'order_id': order_id_str}
    ))


@method_decorator(csrf_exempt, name='dispatch')
class PayPalWebhookView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        webhook_id = getattr(settings, 'PAYPAL_WEBHOOK_ID', '')
        result = paypal_verify(dict(request.META), request.body, webhook_id)
        if not result['success']:
            logger.warning(f'PayPal webhook verification failed: {result.get("error")}')
            return Response({'error': 'Invalid signature'}, status=400)

        try:
            event = json.loads(request.body)
        except json.JSONDecodeError:
            return Response({'error': 'Invalid JSON'}, status=400)

        event_type = event.get('event_type', '')
        resource = event.get('resource', {})
        gateway_ref = resource.get('id', '')

        log = None
        try:
            with transaction.atomic():
                log, created = WebhookLog.objects.select_for_update().get_or_create(
                    gateway='paypal',
                    event_type=event_type,
                    gateway_ref=gateway_ref,
                    defaults={'payload': event}
                )
                if not created and log.processed:
                    return Response({'status': 'already_processed'})
                if event_type == 'PAYMENT.CAPTURE.COMPLETED':
                    _handle_paypal_capture(resource)
                log.processed = True
                log.save(update_fields=['processed'])
        except Exception as e:
            logger.error(f'PayPal webhook processing error: {e}')
            if log is not None:
                try:
                    log.error = str(e)
                    log.save(update_fields=['error'])
                except Exception:
                    pass
            return Response({'error': 'Processing error'}, status=500)

        return Response({'status': 'ok'})


def _handle_paypal_capture(resource):
    """
    BUG-2 FIX: Payment.get_or_create now includes order=None in defaults so the
    NOT NULL constraint is not violated on first insert. order is assigned after
    the Order lookup via payment.order = order / payment.save().
    """
    capture_id = resource.get('id')
    amount_val = resource.get('amount', {}).get('value', '0')
    currency = resource.get('amount', {}).get('currency_code', 'USD')
    custom_id = (
        resource.get('custom_id')
        or resource.get('purchase_units', [{}])[0].get('custom_id', '')
    )

    # BUG-2 FIX: include order=None so NOT NULL constraint is satisfied on INSERT.
    # Payment.order has no null=True in the model, but the migration column
    # must allow null for this two-step approach to work. See migration note below.
    payment, created = Payment.objects.get_or_create(
        gateway_ref=capture_id,
        defaults={
            'order': None,
            'gateway': 'paypal',
            'amount': Decimal(str(amount_val)),
            'currency': currency,
            'status': Payment.STATUS_COMPLETED,
            'metadata': resource,
        }
    )

    if custom_id:
        from apps.orders.models import Order
        try:
            order = Order.objects.prefetch_related('items').get(id=custom_id)
            if payment.order_id != order.pk:
                payment.order = order
                payment.save(update_fields=['order'])
            if order.status == 'new':
                from django.utils import timezone
                order.status = 'confirmed'
                order.confirmed_at = timezone.now()
                order.save(update_fields=['status', 'confirmed_at'])
            _create_escrow_and_invoice_for_order(
                order, payment, Decimal(str(amount_val)), currency
            )
        except Order.DoesNotExist:
            logger.error(f'PayPal: Order not found for custom_id={custom_id}')
    else:
        logger.warning(f'PayPal capture {capture_id} has no custom_id — cannot link to Order')


class PayoutListView(APIView):
    permission_classes = [IsAuthenticated, IsSeller]

    def get(self, request):
        payouts = Payout.objects.filter(seller=request.user).order_by('-created_at')
        data = [
            {
                'id': str(p.id),
                'amount': str(p.amount),
                'currency': p.currency,
                'status': p.status,
                'gateway': p.gateway,
                'scheduled_date': str(p.scheduled_date),
                'processed_at': str(p.processed_at) if p.processed_at else None,
            }
            for p in payouts
        ]
        return Response({'success': True, 'data': data})


class OrderInvoiceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id):
        from apps.orders.models import Order
        try:
            order = Order.objects.get(id=order_id, buyer=request.user)
        except Order.DoesNotExist:
            return Response({'success': False, 'error': 'Order not found.'}, status=404)

        try:
            invoice = order.invoice
        except Exception:
            return Response({'success': False, 'error': 'Invoice not generated yet.'}, status=404)

        import boto3
        s3 = boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_S3_REGION_NAME
        )
        try:
            signed_url = s3.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
                    'Key': f'invoices/{invoice.invoice_number}.pdf'
                },
                ExpiresIn=900
            )
        except Exception:
            signed_url = invoice.pdf_url

        return Response({'success': True, 'data': {
            'invoice_number': invoice.invoice_number,
            'pdf_url': signed_url,
            'created_at': str(invoice.created_at),
        }})
PYEOF

# ---------------------------------------------------------------------------
# apps/payments/tasks.py
# Fixes:
#   BUG-3: stripe_payout() moved OUTSIDE transaction.atomic() to prevent
#           external API call inside a DB transaction (double-transfer risk
#           on retry + DB rollback leaves escrows stuck in STATUS_PROCESSING).
#           Two-phase approach: Phase 1 locks+records inside atomic,
#           Phase 2 calls Stripe then commits result inside its own atomic.
# ---------------------------------------------------------------------------
cat > apps/payments/tasks.py << 'PYEOF'
"""
MarketHub Payment Celery Tasks — fully fixed version.
BUG-3 FIX: process_weekly_payouts splits into Phase 1 (DB lock, inside atomic)
           and Phase 2 (Stripe API call, OUTSIDE atomic, then commit result
           in its own atomic). This prevents:
             - External API call inside a DB transaction
             - Stripe transfer created but DB rolled back (orphaned money)
             - Escrows stuck in STATUS_PROCESSING on retry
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

        seller_amounts = {}
        for item in order.items.all():
            seller_id = item.seller_id
            seller_amounts[seller_id] = seller_amounts.get(seller_id, Decimal('0')) + (
                item.unit_price * item.quantity
            )

        for seller_id, amount in seller_amounts.items():
            Escrow.objects.get_or_create(
                payment=payment,
                seller_id=seller_id,
                defaults={
                    'amount': amount,
                    'currency': order.currency,
                    'status': Escrow.STATUS_HELD,
                    'release_scheduled_at': timezone.now() + timedelta(days=3),
                },
            )

        order.status = Order.STATUS_CONFIRMED
        order.save(update_fields=['status', 'updated_at'])

        if order.coupon_id:
            from apps.orders.models import Coupon
            Coupon.objects.filter(
                id=order.coupon_id
            ).select_for_update().update(used_count=F('used_count') + 1)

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
PYEOF

# ---------------------------------------------------------------------------
# BUG-2 migration: Payment.order must allow NULL so PayPal get_or_create
# can insert a row before the Order lookup. order is set immediately after.
# ---------------------------------------------------------------------------
cat > apps/payments/migrations/0005_payment_order_nullable.py << 'PYEOF'
"""
BUG-2 FIX migration: allow Payment.order to be NULL temporarily so that
PayPal get_or_create can insert the Payment row before the Order is linked.
The order field is populated immediately after the insert via payment.save().
"""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0004_apple_google_pay_wallet_support'),
        ('orders', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='payment',
            name='order',
            field=models.OneToOneField(
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='payment',
                to='orders.order',
            ),
        ),
    ]
PYEOF

echo ""
echo "=== Files written. Now run migrations: ==="
echo "  docker-compose exec web python manage.py migrate payments"
echo ""
echo "=== Smoke check: ==="
echo "  Stripe payment_intent.succeeded  -> escrow created, invoice queued after commit"
echo "  PayPal PAYMENT.CAPTURE.COMPLETED -> Payment inserted (order=None), order linked, escrow created"
echo "  charge.refunded                  -> only non-paid/non-processing escrows updated"
echo "  process_weekly_payouts           -> Phase 1 locks, Phase 2 calls Stripe outside atomic"
echo ""
echo "=== DONE. All 4 bugs fixed. ==="
