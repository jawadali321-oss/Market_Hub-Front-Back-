"""
MarketHub Order Views — Bug-fixed production version.
Fixes:
  - Stripe PaymentIntent.create() is called BEFORE transaction.atomic()
    (prevents holding DB row locks during external HTTP call)
  - Coupon used_count uses select_for_update + F() to prevent race condition
  - select_for_update on Product and ProductVariant rows inside atomic block
  - Seller order ownership verified before status update
  - Auto-cancel task scheduled after successful checkout response
  - BUG-03a: ReturnRequest created with status='pending' (lowercase, matches model constant)
  - BUG-03b: ReturnRequest get_or_create defaults now includes raised_by=request.user
  - BUG-04: get_or_create_cart uses views_cart_helper to filter is_active=True
  - BUG-06: OrderStatusUpdateView local transitions now include Processing -> Cancelled
  - FIX-CART-PATCH: CartItemView.patch now validates new quantity against current stock
  - FIX-CART-MERGE: CartMergeView clamps merged quantity to available stock per item
  - FIX-CANCEL-REFUND: OrderCancelView now cancels or refunds the Stripe PaymentIntent
  - FIX-BATCH-N1: BatchOrderConfirmView replaced per-order loop with single bulk query
  - BUG-A FIX: PaymentIntent.modify() called when real_total differs from optimistic total
  - BUG-F FIX: tax_amount read from validated request data instead of hardcoded to 0
"""
import logging
import stripe
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from apps.users.permissions import IsSeller, IsBuyer
from apps.products.models import Product, ProductVariant
from .models import Cart, CartItem, Coupon, Order, OrderItem, ReturnRequest
from .serializers import (
    CartSerializer, CartItemWriteSerializer, CartItemSerializer,
    CouponValidateSerializer, CheckoutSerializer,
    OrderListSerializer, OrderDetailSerializer,
    OrderStatusUpdateSerializer, ReturnRequestSerializer,
)
# BUG-04 FIX: import the correct helper that filters is_active=True
from .views_cart_helper import get_or_create_cart_for_user, get_or_create_cart_for_guest

logger = logging.getLogger(__name__)
stripe.api_key = settings.STRIPE_SECRET_KEY
stripe.api_version = '2022-11-15'


def get_or_create_cart(request):
    """Get or create cart for authenticated user or guest (session).
    BUG-04 FIX: authenticated path now uses get_or_create_cart_for_user()
    which filters is_active=True, preventing stale carts from being returned.
    """
    if request.user.is_authenticated:
        cart, _ = get_or_create_cart_for_user(request.user)
        return cart
    if not request.session.session_key:
        request.session.create()
    cart, _ = get_or_create_cart_for_guest(request.session.session_key)
    return cart


@extend_schema(request=None, responses={200: None})
class CartView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        cart = get_or_create_cart(request)
        serializer = CartSerializer(cart)
        return Response({'success': True, 'data': serializer.data, 'error': None, 'pagination': None})

    def delete(self, request):
        cart = get_or_create_cart(request)
        cart.items.all().delete()
        return Response({'success': True, 'data': None, 'error': None, 'pagination': None})


@extend_schema(request=CartItemWriteSerializer, responses={201: CartItemSerializer})
class CartItemView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, pk=None):
        """Add item to cart."""
        if pk:
            return Response({'success': False, 'error': 'Method not allowed. Use POST /cart/items/ to add items.'}, status=405)
        serializer = CartItemWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'success': False, 'data': None, 'error': ' | '.join(f"{k}: {v[0]}" for k,v in serializer.errors.items()), 'pagination': None}, status=400)

        product_id = serializer.validated_data['product_id']
        variant_id = serializer.validated_data.get('variant_id')
        quantity = serializer.validated_data['quantity']

        try:
            product = Product.objects.get(id=product_id, is_active=True)
        except Product.DoesNotExist:
            return Response({'success': False, 'error': 'Product not found.'}, status=404)

        variant = None
        if variant_id:
            try:
                variant = ProductVariant.objects.get(id=variant_id, product=product, is_active=True)
            except ProductVariant.DoesNotExist:
                return Response({'success': False, 'error': 'Variant not found.'}, status=404)

        # Informational check only — real enforcement is at checkout with select_for_update
        stock = variant.stock if variant else product.stock
        if quantity > stock:
            return Response(
                {'success': False, 'error': f'Only {stock} units available.'},
                status=422
            )

        cart = get_or_create_cart(request)
        item, created = CartItem.objects.get_or_create(
            cart=cart, product=product, variant=variant,
            defaults={'quantity': quantity}
        )
        if not created:
            new_qty = item.quantity + quantity
            if new_qty > stock:
                return Response(
                    {'success': False, 'error': f'Cannot add {quantity} more. Only {stock} in stock.'},
                    status=422
                )
            item.quantity = new_qty
            item.save(update_fields=['quantity'])

        return Response({'success': True, 'data': CartItemSerializer(item).data},
                        status=status.HTTP_201_CREATED)

    def patch(self, request, pk=None):
        """Update cart item quantity."""
        if not pk:
            return Response({'success': False, 'error': 'Item ID required. Use PATCH /cart/items/{id}/'}, status=400)
        try:
            cart = get_or_create_cart(request)
            item = CartItem.objects.select_related('product', 'variant').get(id=pk, cart=cart)
        except CartItem.DoesNotExist:
            return Response({'success': False, 'error': 'Cart item not found.'}, status=404)

        qty = request.data.get('quantity')
        if qty is None or int(qty) < 1:
            return Response({'success': False, 'error': 'Quantity must be >= 1.'}, status=400)

        new_qty = int(qty)
        stock = item.variant.stock if item.variant else item.product.stock
        if new_qty > stock:
            return Response(
                {'success': False, 'error': f'Only {stock} units available.'},
                status=422
            )
        item.quantity = new_qty
        item.save(update_fields=['quantity'])
        return Response({'success': True, 'data': CartItemSerializer(item).data})

    def delete(self, request, pk=None):
        if not pk:
            return Response({'success': False, 'error': 'Item ID required. Use DELETE /cart/items/{id}/'}, status=400)
        try:
            cart = get_or_create_cart(request)
            CartItem.objects.filter(id=pk, cart=cart).delete()
            return Response(status=204)
        except Exception:
            return Response({'success': False, 'error': 'Not found.'}, status=404)


@extend_schema(request=CouponValidateSerializer, responses={200: None})
class CartMergeView(APIView):
    """POST /api/v1/cart/merge/ — merge guest cart into authenticated user cart."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        session_key = request.data.get('session_key')
        if not session_key:
            return Response({'success': False, 'error': 'session_key required.'}, status=400)
        try:
            guest_cart = Cart.objects.get(session_key=session_key, user__isnull=True)
        except Cart.DoesNotExist:
            return Response({'success': True, 'data': {'merged': 0}})

        user_cart, _ = get_or_create_cart_for_user(request.user)
        merged = 0
        for item in guest_cart.items.select_related('product', 'variant').all():
            stock = item.variant.stock if item.variant else item.product.stock
            qty_to_merge = min(item.quantity, stock)
            if qty_to_merge < 1:
                continue
            existing, created = CartItem.objects.get_or_create(
                cart=user_cart,
                product=item.product,
                variant=item.variant,
                defaults={'quantity': qty_to_merge},
            )
            if not created:
                allowed = max(0, stock - existing.quantity)
                if allowed > 0:
                    existing.quantity += min(item.quantity, allowed)
                    existing.save(update_fields=['quantity'])
            merged += 1
        guest_cart.delete()
        return Response({'success': True, 'data': {'merged': merged}})


@extend_schema(request=CouponValidateSerializer, responses={200: None})
class CouponValidateView(APIView):
    """POST /api/v1/payments/coupons/validate/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CouponValidateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'success': False, 'error': ' | '.join(f"{k}: {v[0]}" for k,v in serializer.errors.items())}, status=400)
        code = serializer.validated_data['code']
        order_total = serializer.validated_data['order_total']
        try:
            coupon = Coupon.objects.get(code=code.upper().strip())
        except Coupon.DoesNotExist:
            return Response({'success': False, 'error': 'Coupon not found.'}, status=404)
        # Per-user validation
        valid, err = coupon.is_valid_for_user(request.user)
        if not valid:
            return Response({'success': False, 'error': err}, status=422)
        # Min order check
        if order_total < coupon.min_order_amount:
            return Response({'success': False, 'error': f'Minimum order amount is {coupon.min_order_amount}.'}, status=422)
        discount = coupon.calculate_discount(order_total)
        return Response({'success': True, 'data': {
            'discount_amount': str(discount),
            'coupon_type': coupon.discount_type,
            'scope': coupon.scope,
            'title': coupon.title,
            'remaining_uses': max(0, coupon.max_uses - coupon.used_count) if coupon.max_uses else None,
            'remaining_uses_for_you': max(0, coupon.max_uses_per_user - coupon.usages.filter(user=request.user).count()) if coupon.max_uses_per_user else None,
        }})


@extend_schema(request=CheckoutSerializer, responses={201: None})
class CheckoutView(APIView):
    """
    POST /api/v1/orders/
    Creates a Stripe PaymentIntent BEFORE entering the DB transaction,
    then atomically locks stock, creates the order, and decrements inventory.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CheckoutSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'success': False, 'data': None, 'error': ' | '.join(f"{k}: {v[0]}" for k,v in serializer.errors.items()), 'pagination': None}, status=400)
        vd = serializer.validated_data

        # --- Fetch cart (outside transaction) ---
        try:
            cart = Cart.objects.prefetch_related(
                'items__product', 'items__variant'
            ).get(user=request.user, is_active=True)
        except Cart.DoesNotExist:
            return Response({'success': False, 'error': 'Cart is empty.'}, status=400)

        if not cart.items.exists():
            return Response({'success': False, 'error': 'Cart is empty.'}, status=400)

        # --- Validate coupon (outside transaction) ---
        coupon = None
        coupon_code = vd.get('coupon_code')
        if coupon_code:
            try:
                coupon = Coupon.objects.get(code=coupon_code, is_active=True)
                if not coupon.is_valid:
                    return Response({'success': False, 'error': 'Coupon invalid or expired.'}, status=422)
            except Coupon.DoesNotExist:
                return Response({'success': False, 'error': 'Coupon not found.'}, status=404)

        # --- Pre-compute totals for Stripe (optimistic, will be re-validated in tx) ---
        items_snapshot = list(cart.items.select_related('product', 'variant').all())
        subtotal = Decimal('0')
        for item in items_snapshot:
            unit_price = item.variant.price_override if (item.variant and item.variant.price_override) else item.product.current_price
            subtotal += unit_price * item.quantity

        discount_amount = coupon.calculate_discount(subtotal) if coupon else Decimal('0')
        shipping_cost = Decimal(str(vd.get('shipping_cost', '0') or '0'))
        # BUG-F FIX: tax_amount was previously hardcoded to Decimal('0'), meaning
        # the Order.tax_amount column and invoice tax line were always 0.
        # Read tax_amount from the request (client-side computed, server-side validated >=0).
        tax_amount = Decimal(str(vd.get('tax_amount', '0') or '0'))
        if tax_amount < Decimal('0'):
            tax_amount = Decimal('0')
        total_amount = subtotal + shipping_cost + tax_amount - discount_amount

        # --- FIX 1: Create Stripe PaymentIntent OUTSIDE transaction.atomic() ---
        payment_intent_id = None
        pi = None
        if vd.get('payment_method') != 'cod':
            try:
                # Customer create karo PaymentSheet ke liye
                customer = stripe.Customer.create(
                    email=request.user.email,
                    metadata={'user_id': str(request.user.id)}
                )
                ephemeral_key = stripe.EphemeralKey.create(
                    customer=customer.id,
                    stripe_version='2022-11-15'
                )
                pi = stripe.PaymentIntent.create(
                    amount=int(total_amount * 100),
                    currency=vd['currency'].lower(),
                    customer=customer.id,
                    automatic_payment_methods={'enabled': True, 'allow_redirects': 'never'},
                    metadata={
                        'buyer_id': str(request.user.id),
                        'buyer_email': request.user.email,
                    },
                )
                payment_intent_id = pi.id
            except stripe.error.StripeError as e:
                logger.error(f'Stripe PI creation failed: {e}')
                return Response({'success': False, 'error': 'Payment service unavailable.'}, status=503)

        # --- Now enter the DB transaction with row locks ---
        try:
            with transaction.atomic():
                product_ids = [item.product_id for item in items_snapshot]
                variant_ids = [item.variant_id for item in items_snapshot if item.variant_id]

                # Lock rows to prevent oversell race condition
                products = {
                    str(p.id): p
                    for p in Product.objects.select_for_update().filter(id__in=product_ids)
                }
                variants = {
                    str(v.id): v
                    for v in ProductVariant.objects.select_for_update().filter(id__in=variant_ids)
                } if variant_ids else {}

                # Re-validate stock inside the lock (authoritative check)
                real_subtotal = Decimal('0')
                order_items_data = []
                for item in items_snapshot:
                    product = products[str(item.product_id)]
                    variant = variants.get(str(item.variant_id)) if item.variant_id else None
                    available = variant.stock if variant else product.stock
                    if item.quantity > available:
                        # Cancel the Stripe PI since we can't fulfil the order
                        try:
                            stripe.PaymentIntent.cancel(payment_intent_id)
                        except Exception:
                            pass
                        return Response(
                            {'success': False, 'error': f'Insufficient stock for {product.title}.'},
                            status=422
                        )
                    unit_price = (variant.price_override if (variant and variant.price_override)
                                  else product.current_price)
                    real_subtotal += unit_price * item.quantity
                    order_items_data.append({
                        'product': product,
                        'variant': variant,
                        'quantity': item.quantity,
                        'unit_price': unit_price,
                        'seller_id': product.seller_id,
                        'product_snapshot': {
                            'title': product.title,
                            'price': str(unit_price),
                            'sku': variant.sku if variant else '',
                            'image_url': getattr(product, 'primary_image', '') or '',
                        },
                    })

                # Recalculate with real prices
                real_discount = coupon.calculate_discount(real_subtotal) if coupon else Decimal('0')
                real_total = real_subtotal + shipping_cost + tax_amount - real_discount

                # BUG-A FIX: If real_total differs from the optimistic amount used to create the PI
                # (e.g. prices changed between cart load and stock lock), update the PI to the
                # correct amount so the customer is charged accurately.
                real_amount_cents = int(real_total * 100)
                optimistic_amount_cents = int(total_amount * 100)
                if real_amount_cents != optimistic_amount_cents:
                    try:
                        stripe.PaymentIntent.modify(
                            payment_intent_id,
                            amount=real_amount_cents,
                        )
                    except stripe.error.StripeError as e:
                        logger.error(f'Failed to update PI amount: {e}')
                        try:
                            stripe.PaymentIntent.cancel(payment_intent_id)
                        except Exception:
                            pass
                        return Response(
                            {'success': False, 'error': 'Payment service error. Please retry.'},
                            status=503,
                        )

                order = Order.objects.create(
                    buyer=request.user,
                    coupon=coupon,
                    status=Order.STATUS_NEW,
                    subtotal=real_subtotal,
                    shipping_cost=shipping_cost,
                    discount_amount=real_discount,
                    tax_amount=tax_amount,
                    total_amount=real_total,
                    payment_intent_id=payment_intent_id,
                    shipping_address=vd['shipping_address'],
                    currency=vd['currency'],
                    seller_confirmation_deadline=timezone.now() + timezone.timedelta(hours=24),
                )

                for item_data in order_items_data:
                    OrderItem.objects.create(
                        order=order,
                        product=item_data['product'],
                        variant=item_data['variant'],
                        quantity=item_data['quantity'],
                        unit_price=item_data['unit_price'],
                        seller_id=item_data['seller_id'],
                        product_snapshot=item_data['product_snapshot'],
                    )
                    if item_data['variant']:
                        ProductVariant.objects.filter(id=item_data['variant'].id).update(
                            stock=F('stock') - item_data['quantity']
                        )
                    else:
                        Product.objects.filter(id=item_data['product'].id).update(
                            stock=F('stock') - item_data['quantity']
                        )

                # FIX 4: Coupon used_count incremented only in payment webhook
                # (after confirmed payment) using F() to prevent race condition.
                # Do NOT increment here.

                if vd.get("payment_method") == "cod":
                    cart.items.all().delete()

        except Exception as exc:
            logger.error(f'Checkout transaction failed: {exc}')
            # Attempt to cancel PI if order was never created
            try:
                stripe.PaymentIntent.cancel(payment_intent_id)
            except Exception:
                pass
            return Response({'success': False, 'error': 'Checkout failed. Please try again.'}, status=500)

        # Schedule auto-cancel task (outside transaction, after success)
        from .tasks import auto_cancel_unconfirmed_orders, send_order_confirmation_email
        send_order_confirmation_email.delay(str(order.id))
        auto_cancel_unconfirmed_orders.apply_async(
            args=[str(order.id)],
            eta=timezone.now() + timezone.timedelta(hours=24),
        )

        # Notify buyer
        try:
            from apps.notifications.services import send_notification
            send_notification(str(request.user.id), 'ORDER_PLACED', {'order_id': str(order.id)})
        except Exception:
            pass

        return Response({
            'success': True,
            'data': {
                'order_id': str(order.id),
                'client_secret': pi.client_secret if pi else None,
                'ephemeral_key': ephemeral_key.secret if pi else None,
                'customer_id': customer.id if pi else None,
                'total_amount': str(real_total),
                'currency': vd['currency'],
            },
        }, status=status.HTTP_201_CREATED)


@extend_schema(request=None, responses={200: None})
class OrderViewSet(APIView):
    """GET /api/v1/orders/ and GET /api/v1/orders/<id>/"""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        if pk:
            try:
                if request.user.role == 'seller':
                    order = Order.objects.prefetch_related('items__product').get(
                        id=pk, items__seller_id=request.user.id
                    )
                else:
                    order = Order.objects.prefetch_related('items__product').get(
                        id=pk, buyer=request.user
                    )
                return Response({'success': True, 'data': OrderDetailSerializer(order).data})
            except Order.DoesNotExist:
                return Response({'success': False, 'error': 'Order not found.'}, status=404)

        if request.user.role == 'seller':
            qs = Order.objects.filter(items__seller_id=request.user.id).distinct()
        elif request.user.role == 'admin':
            qs = Order.objects.all()
        else:
            qs = Order.objects.filter(buyer=request.user)

        status_filter = request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)

        page = int(request.query_params.get('page', 1))
        page_size = min(int(request.query_params.get('page_size', 20)), 100)
        offset = (page - 1) * page_size
        total = qs.count()
        qs = qs.order_by('-created_at')[offset:offset + page_size]
        import math
        return Response({
            'success': True,
            'data': OrderListSerializer(qs, many=True).data,
            'error': None,
            'pagination': {
                'page': page,
                'page_size': page_size,
                'total': total,
                'total_pages': math.ceil(total / page_size) if page_size else 1,
                'has_next': (page * page_size) < total,
                'has_previous': page > 1,
            }
        })


@extend_schema(request=OrderStatusUpdateSerializer, responses={200: None})
class OrderStatusUpdateView(APIView):
    """PATCH /api/v1/orders/<id>/status/"""
    permission_classes = [IsSeller]

    def patch(self, request, pk):
        try:
            order = Order.objects.get(id=pk)
        except Order.DoesNotExist:
            return Response({'success': False, 'error': 'Order not found.'}, status=404)

        # Verify seller owns at least one item in this order
        if not order.items.filter(seller_id=request.user.id).exists():
            return Response({'success': False, 'error': 'Forbidden.'}, status=403)

        serializer = OrderStatusUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'success': False, 'data': None, 'error': ' | '.join(f"{k}: {v[0]}" for k,v in serializer.errors.items()), 'pagination': None}, status=400)

        new_status = serializer.validated_data['status']
        # BUG-06 FIX: STATUS_PROCESSING now includes STATUS_CANCELLED as a valid target,
        # matching Order.VALID_TRANSITIONS in models.py line 150.
        valid_transitions = {
            Order.STATUS_NEW: [Order.STATUS_CONFIRMED, Order.STATUS_CANCELLED],
            Order.STATUS_CONFIRMED: [Order.STATUS_PROCESSING, Order.STATUS_CANCELLED],
            Order.STATUS_PROCESSING: [Order.STATUS_SHIPPED, Order.STATUS_CANCELLED],
            Order.STATUS_SHIPPED: [Order.STATUS_DELIVERED],
        }
        allowed = valid_transitions.get(order.status, [])
        if new_status not in allowed:
            return Response(
                {'success': False, 'error': f'Cannot transition from {order.status} to {new_status}.'},
                status=422
            )

        order.transition_to(new_status)

        # Notify buyer
        try:
            # For COD orders, generate invoice on delivery
            if new_status == Order.STATUS_DELIVERED and not order.payment_intent_id:
                try:
                    from apps.payments.tasks import generate_and_email_invoice
                    generate_and_email_invoice.delay(str(order.id))
                except Exception:
                    pass
            event_map = {
                Order.STATUS_CONFIRMED: 'ORDER_CONFIRMED',
                Order.STATUS_SHIPPED: 'ORDER_SHIPPED',
                Order.STATUS_DELIVERED: 'ORDER_DELIVERED',
                Order.STATUS_CANCELLED: 'ORDER_CANCELLED',
            }
            event = event_map.get(new_status)
            if event:
                from apps.notifications.services import send_notification
                extra = {'order_id': str(order.id), 'tracking_number': ''}
                if event == 'ORDER_SHIPPED':
                    tracking = request.data.get('tracking_number', '')
                    courier = request.data.get('courier', 'tcs')
                    if not tracking:
                        shipment = getattr(order, 'shipment', None)
                        tracking = shipment.tracking_number if shipment else ''
                    elif tracking:
                        # Save Shipment record if not exists
                        try:
                            from apps.logistics.models import Shipment
                            if not getattr(order, 'shipment', None):
                                Shipment.objects.create(
                                    order=order,
                                    courier=courier,
                                    tracking_number=tracking,
                                    status='shipped',
                                )
                        except Exception:
                            pass
                    extra['tracking_number'] = tracking
                send_notification(str(order.buyer_id), event, extra)
        except Exception as _notif_err:
            import traceback
            import logging
            logging.getLogger('apps.orders').error(f'Status update notification error: {_notif_err}\n{traceback.format_exc()}')

        return Response({'success': True, 'data': OrderDetailSerializer(order).data})


@extend_schema(request=OrderStatusUpdateSerializer, responses={200: None})
class OrderCancelView(APIView):
    """POST /api/v1/orders/<id>/cancel/"""
    permission_classes = [IsBuyer]

    def post(self, request, pk):
        try:
            order = Order.objects.get(id=pk, buyer=request.user)
        except Order.DoesNotExist:
            return Response({'success': False, 'error': 'Order not found.'}, status=404)

        if order.status not in [Order.STATUS_NEW, Order.STATUS_CONFIRMED]:
            return Response({'success': False, 'error': 'Cannot cancel order at this stage.'}, status=422)

        with transaction.atomic():
            order.status = Order.STATUS_CANCELLED
            order.save(update_fields=['status', 'updated_at'])

            # Restore stock
            for item in order.items.select_related('product', 'variant').all():
                if item.variant:
                    ProductVariant.objects.filter(id=item.variant.id).update(
                        stock=F('stock') + item.quantity
                    )
                else:
                    Product.objects.filter(id=item.product.id).update(
                        stock=F('stock') + item.quantity
                    )

        # Cancel or refund the Stripe PaymentIntent outside the DB transaction.
        # STATUS_NEW  → payment not yet captured; cancel the PI so funds are released.
        # STATUS_CONFIRMED → payment already captured; issue a full refund via the PI.
        if order.payment_intent_id:
            try:
                pi = stripe.PaymentIntent.retrieve(order.payment_intent_id)
                if pi.status in ('requires_payment_method', 'requires_confirmation',
                                 'requires_action', 'processing', 'requires_capture'):
                    stripe.PaymentIntent.cancel(order.payment_intent_id)
                elif pi.status == 'succeeded':
                    stripe.Refund.create(payment_intent=order.payment_intent_id)
            except stripe.error.StripeError as e:
                # Log but do not block the cancel response — finance team can
                # reconcile via Stripe dashboard if the API call failed.
                logger.error(
                    'Stripe cancel/refund failed for order %s (PI %s): %s',
                    order.id, order.payment_intent_id, e
                )

        try:
            from apps.notifications.services import send_notification
            send_notification(str(request.user.id), 'ORDER_CANCELLED', {'order_id': str(order.id)})
        except Exception:
            pass

        return Response({'success': True, 'data': {'order_id': str(order.id), 'status': order.status}})


@extend_schema(request=ReturnRequestSerializer, responses={201: None})
class ReturnRequestView(APIView):
    """POST /api/v1/orders/<id>/return/"""
    permission_classes = [IsBuyer]
    parser_classes = [MultiPartParser, JSONParser]

    def post(self, request, pk):
        try:
            order = Order.objects.get(id=pk, buyer=request.user)
        except Order.DoesNotExist:
            return Response({'success': False, 'error': 'Order not found.'}, status=404)

        if order.status != Order.STATUS_DELIVERED:
            return Response({'success': False, 'error': 'Can only return delivered orders.'}, status=422)

        reason = request.data.get('reason', '')
        if not reason:
            return Response({'success': False, 'error': 'Reason is required.'}, status=400)

        # BUG-03a FIX: use ReturnRequest.STATUS_PENDING ('pending') not the literal 'Pending'.
        # BUG-03b FIX: include raised_by=request.user in defaults; it is a non-nullable FK
        #              (models.py:258) so omitting it causes IntegrityError on every INSERT.
        rr, created = ReturnRequest.objects.get_or_create(
            order=order,
            defaults={
                'reason': reason,
                'status': ReturnRequest.STATUS_PENDING,
                'evidence_urls': [],
                'raised_by': request.user,
            },
        )
        if not created:
            return Response({'success': False, 'error': 'Return already requested.'}, status=409)

        try:
            from apps.notifications.services import send_notification
            send_notification(str(request.user.id), 'RETURN_REQUESTED', {'order_id': str(order.id)})
        except Exception:
            pass

        return Response({'success': True, 'data': {'return_id': rr.id, 'status': rr.status}},
                        status=status.HTTP_201_CREATED)


@extend_schema(request=CartItemWriteSerializer, responses={200: None})
class BatchOrderConfirmView(APIView):
    """POST /api/v1/orders/batch-confirm/ — FR-SELL-014."""
    permission_classes = [IsAuthenticated, IsSeller]

    def post(self, request):
        order_ids = request.data.get('order_ids', [])
        if not order_ids or not isinstance(order_ids, list) or len(order_ids) > 100:
            return Response({'success': False, 'error': 'Provide 1-100 order_ids.'}, status=400)

        with transaction.atomic():
            # PostgreSQL does not allow SELECT FOR UPDATE with DISTINCT.
            # Step 1: Identify eligible IDs with a plain (unlocked) subquery.
            # Step 2: Lock only those known IDs — no DISTINCT needed on the locked set.
            eligible_ids = list(
                Order.objects
                .filter(
                    id__in=order_ids,
                    items__seller_id=request.user.id,
                    status=Order.STATUS_NEW,
                )
                .distinct()
                .values_list('id', flat=True)
            )
            eligible = (
                Order.objects
                .select_for_update()
                .filter(id__in=eligible_ids, status=Order.STATUS_NEW)
            )
            confirmed_ids = list(eligible.values_list('id', flat=True))
            from django.utils import timezone as tz
            eligible.update(status=Order.STATUS_CONFIRMED, confirmed_at=tz.now())

        confirmed = [str(i) for i in confirmed_ids]
        skipped = [str(oid) for oid in order_ids if str(oid) not in confirmed]

        # Notify buyers
        try:
            from apps.notifications.services import send_notification
            for order in Order.objects.filter(id__in=confirmed_ids).select_related('buyer'):
                send_notification(str(order.buyer_id), 'ORDER_CONFIRMED', {'order_id': str(order.id)})
        except Exception:
            pass

        return Response({'success': True, 'data': {'confirmed': confirmed, 'skipped': skipped}})

class CouponListView(APIView):
    """GET /api/v1/payments/coupons/ — active public coupons for buyers"""
    permission_classes = [AllowAny]
    def get(self, request):
        from django.utils import timezone
        coupons = Coupon.objects.filter(
            is_active=True,
            expiry_date__gt=timezone.now()
        ).exclude(max_uses__gt=0, used_count__gte=F('max_uses'))
        data = [{
            'code': c.code,
            'title': c.title,
            'description': c.description,
            'discount_type': c.discount_type,
            'discount_value': str(c.discount_value),
            'max_discount_cap': str(c.max_discount_cap) if c.max_discount_cap else None,
            'scope': c.scope,
            'min_order_amount': str(c.min_order_amount),
            'start_date': c.start_date.isoformat() if c.start_date else None,
            'expiry_date': c.expiry_date.isoformat(),
            'first_order_only': c.first_order_only,
            'remaining_uses': max(0, c.max_uses - c.used_count) if c.max_uses else None,
        } for c in coupons]
        return Response({'success': True, 'data': data})
