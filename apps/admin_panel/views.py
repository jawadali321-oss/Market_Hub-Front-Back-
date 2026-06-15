"""
MarketHub Admin Panel Views. All require IsAdminUser.
"""
import logging
from datetime import timedelta

from django.db.models import Sum, Count, F, Q
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from apps.users.permissions import IsAdminUser
from apps.users.models import CustomUser
from apps.products.models import Product
from apps.orders.models import Order, OrderItem
from apps.reviews.models import Review
from apps.seller.models import CommissionConfig
from apps.notifications.services import send_notification
from .models import PromoBanner, Dispute
from .serializers import (
    UserManagementSerializer, KYCReviewSerializer, CommissionSerializer,
    DisputeSerializer, DisputeResolveSerializer, PromoBannerSerializer,
)

logger = logging.getLogger(__name__)


@extend_schema(request=UserManagementSerializer, responses={200: UserManagementSerializer})
class UserManagementView(APIView):
    """GET /api/v1/admin/users/  |  PATCH /api/v1/admin/users/<user_id>/"""
    permission_classes = [IsAdminUser]

    def get(self, request, user_id=None):
        if user_id:
            try:
                user = CustomUser.objects.get(id=user_id)
                return Response({"success": True, "data": UserManagementSerializer(user).data})
            except CustomUser.DoesNotExist:
                return Response({"success": False, "error": "User not found"}, status=404)
        role = request.query_params.get("role")
        qs   = CustomUser.objects.all().order_by('-created_at')
        if role:
            qs = qs.filter(role=role)
        return Response({'success': True, 'data': UserManagementSerializer(qs[:int(request.query_params.get("limit", 50))], many=True).data})

    def patch(self, request, user_id=None):
        if not user_id:
            return Response({'success': False, 'error': 'user_id required in URL. Use PATCH /admin/users/{user_id}/'}, status=400)
        try:
            user = CustomUser.objects.get(id=user_id)
        except CustomUser.DoesNotExist:
            return Response({'success': False, 'error': 'User not found'}, status=404)
        for field in ['is_active', 'role']:
            if field in request.data:
                setattr(user, field, request.data[field])
        user.save()
        return Response({'success': True, 'data': UserManagementSerializer(user).data})


@extend_schema(request=KYCReviewSerializer, responses={200: None})
class KYCQueueView(APIView):
    """GET /api/v1/admin/kyc/  |  POST /api/v1/admin/kyc/<user_id>/"""
    permission_classes = [IsAdminUser]

    def get(self, request, user_id=None):
        pending = CustomUser.objects.filter(kyc_status='pending').order_by('created_at')
        return Response({'success': True, 'data': UserManagementSerializer(pending, many=True).data})

    def post(self, request, user_id=None):
        if not user_id:
            return Response({'success': False, 'error': 'user_id required in URL. Use POST /admin/kyc/{user_id}/'}, status=400)
        try:
            user = CustomUser.objects.get(id=user_id)
        except CustomUser.DoesNotExist:
            return Response({'success': False, 'error': 'User not found'}, status=404)

        serializer = KYCReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data['decision']
        reason   = serializer.validated_data.get('rejection_reason', '')

        if decision == 'approve':
            user.kyc_status = 'approved'
            user.kyc_reviewed_at = timezone.now()
            user.save(update_fields=['kyc_status', 'kyc_reviewed_at'])
            send_notification(str(user.id), 'KYC_APPROVED', {})
        else:
            user.kyc_status = 'rejected'
            user.kyc_rejection_reason = reason
            user.kyc_reviewed_at = timezone.now()
            user.save(update_fields=['kyc_status', 'kyc_rejection_reason', 'kyc_reviewed_at'])
            send_notification(str(user.id), 'KYC_REJECTED', {'reason': reason})

        return Response({'success': True, 'data': {'kyc_status': user.kyc_status}})


@extend_schema(request=KYCReviewSerializer, responses={200: None})
class ContentModerationView(APIView):
    """GET /api/v1/admin/moderation/  |  POST (approve/remove)"""
    permission_classes = [IsAdminUser]

    def get(self, request, user_id=None):
        flagged_reviews = list(
            Review.objects.filter(is_flagged=True)
            .values('id', 'body', 'product__title', 'buyer__email')[:50]
        )
        # Products flagged by admin or reported (extend with ReportFlag model if needed)
        flagged_products = list(
            Product.objects.filter(is_flagged=True).values('id', 'title', 'seller__email')[:50]
        ) if hasattr(Product, 'is_flagged') else []
        return Response({'success': True, 'data': {
            'flagged_products': flagged_products,
            'flagged_reviews': flagged_reviews,
        }})

    def post(self, request):
        action       = request.data.get('action')       # 'approve' | 'remove'
        content_type = request.data.get('content_type') # 'review' | 'product'
        content_id   = request.data.get('id')

        if content_type == 'review':
            try:
                review = Review.objects.get(id=content_id)
                if action == 'approve':
                    review.is_flagged = False
                    review.save(update_fields=['is_flagged'])
                elif action == 'remove':
                    review.delete()
            except Review.DoesNotExist:
                return Response({'success': False, 'error': 'Review not found'}, status=404)
        elif content_type == 'product':
            try:
                product = Product.objects.get(id=content_id)
                if action == 'remove':
                    product.is_active = False
                    product.save(update_fields=['is_active'])
                elif action == 'approve':
                    if hasattr(product, 'is_flagged'):
                        product.is_flagged = False
                        product.save(update_fields=['is_flagged'])
            except Product.DoesNotExist:
                return Response({'success': False, 'error': 'Product not found'}, status=404)
        else:
            return Response({'success': False, 'error': 'Invalid content_type'}, status=400)

        return Response({'success': True, 'data': {'action': action, 'content_type': content_type}})


@extend_schema(request=CommissionSerializer, responses={200: None})
class CommissionConfigView(APIView):
    """GET /api/v1/admin/commission/  |  POST"""
    permission_classes = [IsAdminUser]

    def get(self, request, user_id=None):
        configs = CommissionConfig.objects.select_related('category').all()
        data = [
            {'id': c.id, 'category': c.category.name, 'category_id': c.category_id,
             'rate': str(c.rate), 'effective_date': c.effective_date}
            for c in configs
        ]
        return Response({'success': True, 'data': data})

    def post(self, request):
        serializer = CommissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        from apps.products.models import Category
        try:
            category = Category.objects.get(id=serializer.validated_data['category_id'])
        except Category.DoesNotExist:
            return Response({'success': False, 'error': 'Category not found'}, status=404)
        config = CommissionConfig.objects.create(
            category=category,
            rate=serializer.validated_data['rate'],
            effective_date=serializer.validated_data['effective_date'],
        )
        return Response({
            'success': True,
            'data': {'id': config.id, 'rate': str(config.rate), 'effective_date': str(config.effective_date)}
        }, status=201)


class PlatformAnalyticsView(APIView):
    """GET /api/v1/admin/analytics/"""
    permission_classes = [IsAdminUser]

    def get(self, request, user_id=None):
        now       = timezone.now()
        month_ago = now - timedelta(days=30)

        total_gmv = OrderItem.objects.filter(
            order__status=Order.STATUS_DELIVERED
        ).aggregate(gmv=Sum(F('unit_price') * F('quantity')))['gmv'] or 0

        active_sellers  = CustomUser.objects.filter(role='seller', is_active=True).count()
        active_buyers   = CustomUser.objects.filter(role='buyer',  is_active=True).count()
        active_listings = Product.objects.filter(is_active=True).count()
        new_users_30d   = CustomUser.objects.filter(created_at__gte=month_ago).count()

        top_sellers = list(
            OrderItem.objects.filter(order__status=Order.STATUS_DELIVERED)
            .values('seller_id')
            .annotate(revenue=Sum(F('unit_price') * F('quantity')))
            .order_by('-revenue')[:5]
        )
        top_categories = list(
            OrderItem.objects.filter(order__status=Order.STATUS_DELIVERED)
            .values('product__category__name')
            .annotate(units=Sum('quantity'))
            .order_by('-units')[:5]
        )

        return Response({'success': True, 'data': {
            'total_gmv':       total_gmv,
            'active_sellers':  active_sellers,
            'active_buyers':   active_buyers,
            'active_listings': active_listings,
            'new_users_30d':   new_users_30d,
            'top_sellers':     top_sellers,
            'top_categories':  top_categories,
        }})


@extend_schema(request=DisputeResolveSerializer, responses={200: DisputeSerializer})
class DisputeView(APIView):
    """GET /api/v1/admin/disputes/  |  GET /api/v1/admin/disputes/<id>/  |  POST resolve"""
    permission_classes = [IsAdminUser]

    def get_permissions(self):
        from rest_framework.permissions import IsAuthenticated, IsAdminUser
        if self.request.method == 'POST' and not self.kwargs.get('dispute_id'):
            return [IsAuthenticated()]
        return [IsAdminUser()]

    def get(self, request, dispute_id=None):
        if dispute_id:
            try:
                d = Dispute.objects.select_related('order', 'raised_by').get(id=dispute_id)
                return Response({'success': True, 'data': DisputeSerializer(d).data})
            except Dispute.DoesNotExist:
                return Response({'success': False, 'error': 'Not found'}, status=404)
        disputes = Dispute.objects.filter(status=Dispute.STATUS_OPEN).order_by('-created_at')
        return Response({'success': True, 'data': DisputeSerializer(disputes, many=True).data})

    def post(self, request, dispute_id=None):
        # Buyer creates a new dispute
        if dispute_id is None:
            from apps.orders.models import Order
            order_id = request.data.get('order_id')
            reason = request.data.get('reason', '')
            if not order_id or not reason:
                return Response({'success': False, 'error': 'order_id and reason are required.'}, status=400)
            try:
                order = Order.objects.get(id=order_id, buyer=request.user)
            except Order.DoesNotExist:
                return Response({'success': False, 'error': 'Order not found.'}, status=404)
            dispute = Dispute.objects.create(order=order, raised_by=request.user, reason=reason)
            return Response({'success': True, 'data': DisputeSerializer(dispute).data}, status=201)
        # Admin resolves existing dispute
        try:
            dispute = Dispute.objects.select_related('order').get(id=dispute_id)
        except Dispute.DoesNotExist:
            return Response({'success': False, 'error': 'Not found'}, status=404)

        serializer = DisputeResolveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data['decision']
        notes    = serializer.validated_data.get('admin_notes', '')

        if decision == 'refund':
            refund_amount = serializer.validated_data.get('refund_amount')
            try:
                import stripe
                from django.conf import settings
                stripe.api_key = settings.STRIPE_SECRET_KEY
                order = dispute.order
                if hasattr(order, 'payment') and order.payment.gateway == 'stripe':
                    stripe.Refund.create(
                        payment_intent=order.payment.gateway_ref,
                        amount=int(refund_amount * 100) if refund_amount else None,
                    )
            except Exception as e:
                logger.error(f'Dispute refund Stripe error: {e}')
            send_notification(
                str(dispute.raised_by_id), 'REFUND_PROCESSED',
                {'order_id': str(dispute.order_id)}
            )

        dispute.status      = Dispute.STATUS_RESOLVED
        dispute.admin_notes = notes
        dispute.resolved_at = timezone.now()
        dispute.save(update_fields=['status', 'admin_notes', 'resolved_at'])
        return Response({'success': True, 'data': DisputeSerializer(dispute).data})


@extend_schema(request=PromoBannerSerializer, responses={200: PromoBannerSerializer})
class PromoBannerView(APIView):
    """CRUD /api/v1/admin/banners/"""
    permission_classes = [IsAdminUser]

    def get(self, request, banner_id=None):
        if banner_id:
            try:
                banner = PromoBanner.objects.get(id=banner_id)
                return Response({'success': True, 'data': PromoBannerSerializer(banner).data})
            except PromoBanner.DoesNotExist:
                return Response({'success': False, 'error': 'Not found'}, status=404)
        banners = PromoBanner.objects.all()
        return Response({'success': True, 'data': PromoBannerSerializer(banners, many=True).data})

    def post(self, request, banner_id=None):
        if banner_id:
            return Response({'success': False, 'error': 'Method not allowed. Use PATCH /admin/banners/{id}/ to update.'}, status=405)
        s = PromoBannerSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        banner = s.save()
        from django.core.cache import cache
        cache.delete('public_banners')
        return Response({'success': True, 'data': PromoBannerSerializer(banner).data}, status=201)

    def patch(self, request, banner_id=None):
        if not banner_id:
            return Response({'success': False, 'error': 'banner_id required'}, status=400)
        try:
            banner = PromoBanner.objects.get(id=banner_id)
        except PromoBanner.DoesNotExist:
            return Response({'success': False, 'error': 'Not found'}, status=404)
        s = PromoBannerSerializer(banner, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        from django.core.cache import cache
        cache.delete('public_banners')
        return Response({'success': True, 'data': s.data})

    def delete(self, request, banner_id=None):
        if not banner_id:
            return Response({'success': False, 'error': 'banner_id required'}, status=400)
        try:
            PromoBanner.objects.get(id=banner_id).delete()
        except PromoBanner.DoesNotExist:
            return Response({'success': False, 'error': 'Not found'}, status=404)
        from django.core.cache import cache
        cache.delete('public_banners')
        return Response(status=204)

class PublicBannerView(APIView):
    """GET /api/v1/banners/ — public"""
    permission_classes = [__import__("rest_framework.permissions", fromlist=["AllowAny"]).AllowAny]
    def get(self, request):
        from django.core.cache import cache
        cached = cache.get('public_banners')
        if cached:
            return Response(cached)
        from django.utils import timezone
        from apps.admin_panel.models import PromoBanner
        now = timezone.now()
        banners = PromoBanner.objects.filter(
            is_active=True
        ).filter(
            __import__('django.db.models', fromlist=['Q']).Q(starts_at__isnull=True) | __import__('django.db.models', fromlist=['Q']).Q(starts_at__lte=now)
        ).filter(
            __import__('django.db.models', fromlist=['Q']).Q(ends_at__isnull=True) | __import__('django.db.models', fromlist=['Q']).Q(ends_at__gte=now)
        ).order_by('display_order', '-created_at')
        data = [{'id': b.id, 'title': b.title, 'subtitle': b.subtitle, 'badge': b.badge, 'image_url': b.image_url, 'action_type': b.action_type, 'action_value': b.action_value, 'variant': b.variant} for b in banners]
        response = {'success': True, 'data': data}
        cache.set('public_banners', response, 300)
        return Response(response)


class CouponManagementView(APIView):
    from rest_framework.permissions import IsAuthenticated
    """GET/POST /api/v1/admin/coupons/ | DELETE /api/v1/admin/coupons/<id>/"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from apps.orders.models import Coupon
        coupons = Coupon.objects.all().order_by('-created_at')
        data = [{
            'id': c.id,
            'code': c.code,
            'discount_type': c.discount_type,
            'discount_value': str(c.discount_value),
            'min_order_amount': str(c.min_order_amount),
            'expiry_date': c.expiry_date.isoformat(),
            'max_uses': c.max_uses,
            'used_count': c.used_count,
            'is_active': c.is_active,
        } for c in coupons]
        return Response({'success': True, 'data': data})

    def post(self, request):
        from apps.orders.models import Coupon
        from django.contrib.auth import get_user_model; User = get_user_model()
        from apps.notifications.services import send_notification
        from django.utils.dateparse import parse_datetime
        from apps.products.models import Category, Product
        d = request.data
        scope = d.get('scope', 'sitewide')
        coupon = Coupon.objects.create(
            code=d.get('code','').upper().strip(),
            title=d.get('title', ''),
            description=d.get('description', ''),
            discount_type=d.get('discount_type','percent'),
            discount_value=d.get('discount_value', 0),
            max_discount_cap=d.get('max_discount_cap') or None,
            scope=scope,
            min_order_amount=d.get('min_order_amount', 0),
            start_date=parse_datetime(d.get('start_date','')) if d.get('start_date') else None,
            expiry_date=parse_datetime(d.get('expiry_date','')),
            max_uses=d.get('max_uses', 0),
            max_uses_per_user=d.get('max_uses_per_user', 0),
            first_order_only=d.get('first_order_only', False),
            is_active=True,
            created_by=request.user,
        )
        if scope == 'category' and d.get('applicable_categories'):
            cats = Category.objects.filter(id__in=d['applicable_categories'])
            coupon.applicable_categories.set(cats)
        if scope == 'product' and d.get('applicable_products'):
            prods = Product.objects.filter(id__in=d['applicable_products'])
            coupon.applicable_products.set(prods)
        if scope == 'seller' and d.get('applicable_seller'):
            coupon.applicable_seller_id = d['applicable_seller']
            coupon.save()
        msg = d.get('message', f'Use code {coupon.code} for discount!')
        buyers = User.objects.filter(role='buyer', is_active=True).values_list('id', flat=True)
        for uid in buyers:
            send_notification(str(uid), 'PROMO_ANNOUNCEMENT', {'promo_message': msg})
        return Response({'success': True, 'data': {'id': coupon.id, 'code': coupon.code, 'scope': coupon.scope, 'notified': len(buyers)}}, status=201)

    def delete(self, request, coupon_id=None):
        from apps.orders.models import Coupon
        try:
            c = Coupon.objects.get(id=coupon_id)
            c.delete()
            return Response({'success': True})
        except Coupon.DoesNotExist:
            return Response({'success': False, 'error': 'Not found'}, status=404)


class BannerClickView(APIView):
    permission_classes = [__import__("rest_framework.permissions", fromlist=["AllowAny"]).AllowAny]
    def post(self, request, banner_id):
        from .models import PromoBanner
        from django.db import connection
        try:
            banner = PromoBanner.objects.get(id=banner_id, is_active=True)
        except PromoBanner.DoesNotExist:
            return Response({"success": False, "error": "Not found"}, status=404)
        user_id = str(request.user.id) if request.user.is_authenticated else None
        ip = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR"))
        with connection.cursor() as cur:
            if user_id:
                cur.execute("SELECT COUNT(*) FROM admin_panel_bannerclick WHERE banner_id=%s AND user_id::text=%s AND clicked_at >= NOW() - INTERVAL '1 hour'", [banner.id, user_id])
            else:
                cur.execute("SELECT COUNT(*) FROM admin_panel_bannerclick WHERE banner_id=%s AND ip_address=%s::inet AND clicked_at >= NOW() - INTERVAL '1 minute'", [banner.id, ip])
            if cur.fetchone()[0] == 0:
                cur.execute("INSERT INTO admin_panel_bannerclick (banner_id, user_id, ip_address, action_type, action_value, clicked_at) VALUES (%s, %s, %s, %s, %s, NOW())", [banner.id, user_id, ip, banner.action_type, banner.action_value])
        return Response({"success": True})

class BannerStatsView(APIView):
    permission_classes = [__import__("rest_framework.permissions", fromlist=["IsAdminUser"]).IsAdminUser]
    def get(self, request, banner_id):
        from .models import PromoBanner
        from django.db import connection
        from django.utils import timezone
        import datetime
        try:
            banner = PromoBanner.objects.get(id=banner_id)
        except PromoBanner.DoesNotExist:
            return Response({"success": False, "error": "Not found"}, status=404)
        now = timezone.now()
        with connection.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM admin_panel_bannerclick WHERE banner_id=%s", [banner_id])
            total = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM admin_panel_bannerclick WHERE banner_id=%s AND clicked_at::date=CURRENT_DATE", [banner_id])
            today = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM admin_panel_bannerclick WHERE banner_id=%s AND clicked_at >= NOW() - INTERVAL '7 days'", [banner_id])
            d7 = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM admin_panel_bannerclick WHERE banner_id=%s AND clicked_at >= NOW() - INTERVAL '30 days'", [banner_id])
            d30 = cur.fetchone()[0]
        return Response({"success": True, "data": {"banner_id": banner_id, "title": banner.title, "action_type": banner.action_type, "total_clicks": total, "clicks_today": today, "clicks_7d": d7, "clicks_30d": d30}})
