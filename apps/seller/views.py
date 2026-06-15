"""
MarketHub Seller Dashboard Views.
All views require IsSeller permission.
ORM-only: no raw SQL.
"""
import csv
import io
import logging
from decimal import Decimal
from datetime import date, timedelta

import boto3
from django.conf import settings
from django.db.models import Sum, Count, F, Q
from django.db.models.functions import TruncDate
from django.http import StreamingHttpResponse, HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from apps.users.permissions import IsSeller, IsAdminUser
from apps.notifications.services import send_notification
from apps.orders.models import Order, OrderItem
from apps.payments.models import Payout
from apps.products.models import Product
from .models import CommissionConfig
from .serializers import (
    DashboardSerializer, AnalyticsSerializer, InventoryProductSerializer,
    PayoutSerializer, CommissionConfigSerializer, KYCUploadSerializer,
    TopProductSerializer, LowStockProductSerializer,
)

logger = logging.getLogger(__name__)


def _date_range_filter(request):
    """Parse ?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD from request."""
    today = date.today()
    start_str = request.query_params.get('start_date')
    end_str = request.query_params.get('end_date')
    try:
        start = date.fromisoformat(start_str) if start_str else today - timedelta(days=30)
        end = date.fromisoformat(end_str) if end_str else today
    except ValueError:
        start = today - timedelta(days=30)
        end = today
    return start, end


@extend_schema(request=None, responses={200: None})
class DashboardView(APIView):
    """
    GET /api/v1/seller/dashboard/
    Returns revenue metrics, order counts, top 5 products, low-stock alerts.
    """
    permission_classes = [IsSeller]

    def get(self, request):
        seller = request.user
        now = timezone.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = today_start - timedelta(days=7)
        month_start = today_start - timedelta(days=30)

        delivered_statuses = [Order.STATUS_DELIVERED]
        paid_items_qs = OrderItem.objects.filter(
            seller_id=seller.id,
            order__status__in=delivered_statuses
        )

        def revenue_since(dt):
            # BUG-G FIX: Revenue is earned when an order is DELIVERED, not when it is
            # created. Using order__created_at inflated revenue by including orders that
            # were placed but not yet delivered (or even cancelled). Use delivered_at
            # which is set by Order.transition_to(STATUS_DELIVERED).
            result = paid_items_qs.filter(
                order__delivered_at__gte=dt
            ).aggregate(
                total=Sum(F('unit_price') * F('quantity'))
            )
            return result['total'] or Decimal('0.00')

        revenue_today = revenue_since(today_start)
        revenue_week = revenue_since(week_start)
        revenue_month = revenue_since(month_start)

        orders_today = Order.objects.filter(
            items__seller_id=seller.id,
            created_at__gte=today_start
        ).distinct().count()

        pending_orders = Order.objects.filter(
            items__seller_id=seller.id,
            status=Order.STATUS_NEW
        ).distinct().count()

        # Top 5 products by units sold (all time)
        top_items = (
            OrderItem.objects
            .filter(seller_id=seller.id, order__status=Order.STATUS_DELIVERED)
            .values('product_id', 'product__title')
            .annotate(
                units_sold=Sum('quantity'),
                revenue=Sum(F('unit_price') * F('quantity'))
            )
            .order_by('-revenue')[:5]
        )
        top_5 = [
            {
                'id': item['product_id'],
                'title': item['product__title'],
                'units_sold': item['units_sold'],
                'revenue': item['revenue'],
            }
            for item in top_items
        ]

        # Low stock alerts
        threshold = settings.LOW_STOCK_THRESHOLD
        low_stock_qs = Product.objects.filter(
            seller=seller,
            is_active=True,
            stock__lte=threshold
        ).values('id', 'title', 'stock')[:20]

        data = {
            'revenue_today': revenue_today,
            'revenue_week': revenue_week,
            'revenue_month': revenue_month,
            'orders_today': orders_today,
            'pending_orders': pending_orders,
            'top_5_products': list(top_5),
            'low_stock_alerts': list(low_stock_qs),
        }
        return Response({'success': True, 'data': data})


@extend_schema(request=None, responses={200: None})
class AnalyticsView(APIView):
    """
    GET /api/v1/seller/analytics/
    Query params: start_date, end_date, format=csv|pdf
    Returns daily revenue breakdown. Exportable as CSV or PDF.
    """
    permission_classes = [IsSeller]

    def get(self, request):
        seller = request.user
        start, end = _date_range_filter(request)
        export_format = request.query_params.get('format', 'json').lower()

        daily_qs = (
            OrderItem.objects
            .filter(
                seller_id=seller.id,
                order__status=Order.STATUS_DELIVERED,
                order__created_at__date__gte=start,
                order__created_at__date__lte=end,
            )
            .annotate(date=TruncDate('order__created_at'))
            .values('date')
            .annotate(
                revenue=Sum(F('unit_price') * F('quantity')),
                orders=Count('order', distinct=True),
                units_sold=Sum('quantity'),
            )
            .order_by('date')
        )

        rows = list(daily_qs)

        if export_format == 'csv':
            return self._csv_response(rows, seller, start, end)

        if export_format == 'pdf':
            return self._pdf_response(rows, seller, start, end)

        return Response({'success': True, 'data': rows})

    def _csv_response(self, rows, seller, start, end):
        def generate():
            yield 'date,revenue,orders,units_sold\n'
            for row in rows:
                yield f"{row['date']},{row['revenue']},{row['orders']},{row['units_sold']}\n"

        response = StreamingHttpResponse(generate(), content_type='text/csv')
        response['Content-Disposition'] = (
            f'attachment; filename="analytics_{start}_{end}.csv"'
        )
        return response

    def _pdf_response(self, rows, seller, start, end):
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib import colors
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
            from reportlab.lib.styles import getSampleStyleSheet
        except ImportError:
            return Response({'error': 'reportlab not installed'}, status=500)

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4)
        styles = getSampleStyleSheet()
        elements = [
            Paragraph(f'MarketHub Analytics Report', styles['Title']),
            Paragraph(f'Seller: {seller.email} | Period: {start} to {end}', styles['Normal']),
        ]
        table_data = [['Date', 'Revenue', 'Orders', 'Units Sold']]
        for row in rows:
            table_data.append([
                str(row['date']), str(row['revenue']),
                str(row['orders']), str(row['units_sold'])
            ])
        t = Table(table_data)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1A3C5E')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        elements.append(t)
        doc.build(elements)
        buffer.seek(0)
        response = HttpResponse(buffer.read(), content_type='application/pdf')
        response['Content-Disposition'] = (
            f'attachment; filename="analytics_{start}_{end}.pdf"'
        )
        return response


@extend_schema(request=None, responses={200: None})
class InventoryView(APIView):
    """
    GET /api/v1/seller/inventory/
    Query params: low_stock=true
    Lists all seller products with stock levels.
    """
    permission_classes = [IsSeller]

    def get(self, request):
        seller = request.user
        qs = Product.objects.filter(seller=seller).order_by('stock')
        low_stock = request.query_params.get('low_stock', '').lower() == 'true'
        if low_stock:
            qs = qs.filter(stock__lte=settings.LOW_STOCK_THRESHOLD)
        serializer = InventoryProductSerializer(qs, many=True)
        return Response({'success': True, 'data': serializer.data})


@extend_schema(request=None, responses={200: None})
class PayoutListView(APIView):
    """
    GET /api/v1/seller/payouts/
    Lists payout history for the authenticated seller.
    """
    permission_classes = [IsSeller]

    def get(self, request):
        payouts = Payout.objects.filter(seller=request.user).order_by('-created_at')
        serializer = PayoutSerializer(payouts, many=True)
        return Response({'success': True, 'data': serializer.data})


@extend_schema(request=None, responses={200: None})
class KYCStatusView(APIView):
    """
    GET /api/v1/seller/kyc/status/
    Returns current KYC status and, if approved, a 15-min signed URL.
    """
    permission_classes = [IsSeller]

    def get(self, request):
        user = request.user
        data = {
            'kyc_status': user.kyc_status,
            'kyc_submitted_at': user.kyc_submitted_at,
            'kyc_reviewed_at': user.kyc_reviewed_at,
            'kyc_rejection_reason': user.kyc_rejection_reason,
            'document_url': None,
        }
        if user.kyc_document_url and user.kyc_status == 'approved':
            try:
                s3 = boto3.client(
                    's3',
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                    region_name=settings.AWS_S3_REGION_NAME,
                )
                url = s3.generate_presigned_url(
                    'get_object',
                    Params={
                        'Bucket': settings.AWS_S3_KYC_BUCKET_NAME,
                        'Key': user.kyc_document_url,
                    },
                    ExpiresIn=900,
                )
                data['document_url'] = url
            except Exception as e:
                logger.error(f'KYC signed URL error: {e}')

        return Response({'success': True, 'data': data})


@extend_schema(request=KYCUploadSerializer, responses={200: None})
class KYCUploadView(APIView):
    """
    POST /api/v1/seller/kyc/upload/
    Upload KYC document to S3 private bucket (async, encrypted — same path as users/views.py).
    """
    permission_classes = [IsSeller]
    parser_classes = [MultiPartParser]

    def post(self, request):
        from apps.users.tasks import upload_kyc_to_s3
        from apps.users.serializers import KYCUploadSerializer as UserKYCUploadSerializer
        from django.utils import timezone as tz
        serializer = UserKYCUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        doc = serializer.validated_data['document']
        doc_type = serializer.validated_data.get('document_type', 'national_id')
        user = request.user
        upload_kyc_to_s3.delay(str(user.id), doc.read(), doc.name, doc_type)
        user.kyc_status = 'pending'
        user.kyc_submitted_at = tz.now()
        user.save(update_fields=['kyc_status', 'kyc_submitted_at'])
        return Response({'success': True, 'data': {'kyc_status': 'pending'}})

@extend_schema(request=KYCUploadSerializer, responses={201: None})
class ShipmentCreateView(APIView):
    """
    POST /api/v1/seller/shipments/
    Generates waybill via logistics adapter.
    Delegated to logistics app — kept here for seller-facing URL.
    """
    permission_classes = [IsSeller]

    def post(self, request):
        from apps.logistics.views import ShipmentCreateView as LogisticsShipmentCreate
        return LogisticsShipmentCreate().post(request)
