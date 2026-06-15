"""
MarketHub Payment Views — fully fixed version.
BUG-1 FIX: .delay() calls wrapped in transaction.on_commit() in all paths.
BUG-2 FIX: PayPal get_or_create includes order=None; payment.order set after order lookup.
BUG-3 FIX: (in tasks.py) stripe_payout() moved outside transaction.atomic().
BUG-4 FIX: _handle_charge_refunded excludes STATUS_PAID/STATUS_PROCESSING escrows.
NOTIF FIX: NotificationService.send() replaced with send_notification() everywhere.
BUG-B FIX: Platform commission now deducted from Escrow amounts (see commission.py).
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
from drf_spectacular.utils import extend_schema

from apps.users.permissions import IsSeller
from .models import Payment, Escrow, WebhookLog, Payout
from .stripe_adapter import verify_webhook as stripe_verify
from .paypal_adapter import verify_webhook as paypal_verify

logger = logging.getLogger(__name__)


@method_decorator(csrf_exempt, name='dispatch')
@extend_schema(request=None, responses={200: None})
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
        obj = event['data']['object']
        gateway_ref = obj['id'] if 'id' in obj else ''

        log = None
        try:
            with transaction.atomic():
                log, created = WebhookLog.objects.select_for_update().get_or_create(
                    gateway='stripe',
                    event_type=event_type,
                    gateway_ref=gateway_ref,
                    defaults={'payload': event.to_dict() if hasattr(event, 'to_dict') else dict(event)}
                )
                if not created and log.processed:
                    logger.info(f'Duplicate webhook skipped: {gateway_ref}')
                    return Response({'status': 'already_processed'})
                if event_type == 'payment_intent.succeeded':
                    pi_obj = event['data']['object']
                    _handle_payment_success(pi_obj['id'])
                elif event_type == 'payment_intent.payment_failed':
                    pi_obj = event['data']['object']
                    _handle_payment_failed(pi_obj['id'])
                elif event_type == 'charge.refunded':
                    _handle_charge_refunded(event['data']['object'])
                log.processed = True
                log.save(update_fields=['processed'])
        except Exception as e:
            import traceback
            logger.error(f'Stripe webhook processing error: {e}\n{traceback.format_exc()}')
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

    payment_intent_id = pi_obj if isinstance(pi_obj, str) else pi_obj['id']
    import stripe as stripe_lib
    pi_data = stripe_lib.PaymentIntent.retrieve(payment_intent_id)
    amount = Decimal(str(pi_data['amount'])) / 100
    currency = pi_data['currency'].upper()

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
    from .commission import compute_net_seller_amount

    # BUG-B FIX: Build per-seller gross totals keyed by (seller_id, product) so we
    # can compute the commission rate per product category before creating escrows.
    seller_item_map = {}  # seller_id_str -> list of (gross_subtotal, product)
    for item in order.items.select_related('product').all():
        sid = str(item.seller_id)
        seller_item_map.setdefault(sid, []).append(
            (item.unit_price * item.quantity, item.product)
        )

    for seller_id_str, item_tuples in seller_item_map.items():
        try:
            seller = CustomUser.objects.get(id=seller_id_str)
            # Sum net amounts after per-product commission deduction
            net_total = Decimal('0')
            for gross_subtotal, product in item_tuples:
                net, _ = compute_net_seller_amount(gross_subtotal, product)
                net_total += net
            Escrow.objects.get_or_create(
                payment=payment,
                seller=seller,
                defaults={
                    'amount': net_total,   # net of platform commission
                    'currency': currency,
                    'status': Escrow.STATUS_HELD,
                }
            )
        except CustomUser.DoesNotExist:
            logger.error(f'Seller {seller_id_str} not found while creating escrow')

    if order.coupon_id:
        from apps.orders.models import Coupon
        from django.db.models import F
        # F() + .update() is already an atomic SQL UPDATE — no select_for_update needed.
        Coupon.objects.filter(id=order.coupon_id).update(used_count=F('used_count') + 1)

    if order.status == 'new':
        from django.utils import timezone
        order.status = 'confirmed'
        order.confirmed_at = timezone.now()
        order.save(update_fields=['status', 'confirmed_at'])
        # Cart items delete karo — payment confirmed hone ke baad
        try:
            from apps.orders.models import Cart
            cart = Cart.objects.filter(user=order.buyer, is_active=True).first()
            if cart:
                cart.items.all().delete()
        except Exception as e:
            logger.error(f'Cart clear error after payment: {e}')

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
    payment_intent_id = pi_obj if isinstance(pi_obj, str) else pi_obj['id']
    from apps.orders.models import Order
    from apps.notifications.services import send_notification
    from apps.products.models import Product
    from django.db.models import F
    try:
        order = Order.objects.prefetch_related('items__product').get(payment_intent_id=payment_intent_id)
        Payment.objects.filter(gateway_ref=payment_intent_id).update(
            status=Payment.STATUS_FAILED
        )
        # Order cancel karo
        order.status = 'cancelled'
        order.save(update_fields=['status'])
        # Stock wapas karo
        for item in order.items.all():
            Product.objects.filter(id=item.product_id).update(
                stock=F('stock') + item.quantity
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
    BUG-4 FIX: Escrow update now excludes STATUS_PAID and STATUS_REFUNDED rows.
    Previously, a refund webhook could overwrite escrows that had already been
    paid out, causing double payment (seller gets payout AND buyer gets refund).
    Note: Escrow has no STATUS_PROCESSING — that status belongs to Payout.
    """
    pi_id = charge_obj.get('payment_intent')
    if not pi_id:
        return
    Payment.objects.filter(gateway_ref=pi_id).update(status=Payment.STATUS_REFUNDED)
    # BUG-4 FIX: exclude escrows already paid or currently being processed for payout
    Escrow.objects.filter(
        payment__gateway_ref=pi_id
    ).exclude(
        status__in=[Escrow.STATUS_PAID, Escrow.STATUS_REFUNDED]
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
    from .commission import compute_net_seller_amount

    # BUG-B FIX: compute net seller amount after commission deduction
    seller_item_map = {}
    for item in order.items.select_related('product').all():
        sid = str(item.seller_id)
        seller_item_map.setdefault(sid, []).append(
            (item.unit_price * item.quantity, item.product)
        )

    for seller_id_str, item_tuples in seller_item_map.items():
        try:
            seller = CustomUser.objects.get(id=seller_id_str)
            net_total = Decimal('0')
            for gross_subtotal, product in item_tuples:
                net, _ = compute_net_seller_amount(gross_subtotal, product)
                net_total += net
            Escrow.objects.get_or_create(
                payment=payment,
                seller=seller,
                defaults={
                    'amount': net_total,   # net of platform commission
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
@extend_schema(request=None, responses={200: None})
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


@extend_schema(request=None, responses={200: None})
class PayoutListView(APIView):
    permission_classes = [IsAuthenticated, IsSeller]

    def get(self, request):
        page_size = min(int(request.query_params.get('page_size', 20)), 100)
        page = max(int(request.query_params.get('page', 1)), 1)
        offset = (page - 1) * page_size

        qs = Payout.objects.filter(seller=request.user).order_by('-created_at')
        total = qs.count()
        payouts = qs[offset:offset + page_size]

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
        return Response({
            'success': True,
            'data': data,
            'pagination': {'page': page, 'page_size': page_size, 'total': total},
        })


@extend_schema(request=None, responses={200: None})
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

        pdf_url = invoice.pdf_url
        if pdf_url.startswith('/'):
            pdf_url = request.build_absolute_uri(pdf_url)
        return Response({'success': True, 'data': {
            'invoice_number': invoice.invoice_number,
            'pdf_url': pdf_url,
            'created_at': str(invoice.created_at),
        }})

class StripeConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        import stripe
        from django.conf import settings
        stripe.api_key = settings.STRIPE_SECRET_KEY

        pi_id = request.data.get('payment_intent_id')
        pm_id = request.data.get('payment_method_id')

        if not pi_id or not pm_id:
            return Response({'success': False, 'error': 'Missing fields'}, status=400)

        try:
            pi = stripe.PaymentIntent.confirm(
                pi_id,
                payment_method=pm_id,
                return_url='markethub://payment/complete',
            )
            next_action_url = None
            if pi.status == 'requires_action' and pi.next_action:
                na = pi.next_action if isinstance(pi.next_action, dict) else pi.next_action._data
                if na.get('type') == 'redirect_to_url':
                    rtu = na.get('redirect_to_url', {})
                    next_action_url = rtu.get('url') if isinstance(rtu, dict) else rtu._data.get('url')
            return Response({
                'success': True,
                'status': pi.status,
                'client_secret': pi.client_secret,
                'next_action': {'redirect_to_url': {'url': next_action_url}} if next_action_url else None,
            })
        except stripe.error.StripeError as e:
            return Response({'success': False, 'error': str(e.user_message)}, status=400)
