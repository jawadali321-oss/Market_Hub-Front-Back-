"""MarketHub Logistics Views."""
import logging
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from .serializers import ShipmentSerializer, ShipmentCreateSerializer, ShippingRateSerializer
from apps.users.permissions import IsSeller
from .models import Shipment, CourierWebhookLog
from .serializers import ShipmentSerializer
from .factory import get_adapter

logger = logging.getLogger(__name__)


@extend_schema(request=ShipmentCreateSerializer, responses={201: ShipmentSerializer})
@extend_schema(request=None, responses={201: None})
class ShipmentCreateView(APIView):
    """POST /api/v1/seller/shipments/ — FR-LOG-003."""
    permission_classes = [IsAuthenticated, IsSeller]

    def post(self, request):
        order_id = request.data.get('order_id')
        courier = request.data.get('courier', 'tcs')
        if not order_id:
            return Response({'success': False, 'error': 'order_id required.'}, status=400)
        try:
            from apps.orders.models import Order
            order = Order.objects.get(id=order_id)
        except Order.DoesNotExist:
            return Response({'success': False, 'error': 'Order not found.'}, status=404)
        warehouse_address = request.data.get('warehouse_address', {})
        try:
            adapter = get_adapter(courier)
            result = adapter.create_shipment(order, warehouse_address)
            if not result.get('success'):
                return Response({'success': False, 'error': result.get('error', 'Courier error')}, status=503)
            shipment = Shipment.objects.create(
                order=order, courier=courier,
                tracking_number=result.get('tracking_number', ''),
                waybill_url=result.get('waybill_url', ''),
                status='Created',
            )
            return Response({'success': True, 'data': ShipmentSerializer(shipment).data}, status=201)
        except Exception as e:
            logger.error(f'Shipment create error: {e}')
            return Response({'success': False, 'error': str(e)}, status=503)


@extend_schema(request=None, responses={200: None})
class CourierWebhookView(APIView):
    """POST /api/v1/logistics/webhook/<courier>/"""
    permission_classes = [AllowAny]

    def post(self, request, courier):
        # BUG-07 FIX: verify shared secret before processing any payload.
        # Couriers must send the token in the X-Courier-Token header.
        # Set COURIER_WEBHOOK_TOKEN in your .env file.
        from django.conf import settings
        expected_token = getattr(settings, 'COURIER_WEBHOOK_TOKEN', '')
        received_token = request.META.get('HTTP_X_COURIER_TOKEN', '')
        if not expected_token or received_token != expected_token:
            logger.warning(
                f'CourierWebhookView: invalid or missing token from courier={courier}'
            )
            return Response({'error': 'Unauthorized'}, status=401)
        payload = request.data
        tracking_number = payload.get('tracking_number', '')
        new_status = payload.get('status', '')
        CourierWebhookLog.objects.create(
            courier=courier, tracking_number=tracking_number,
            raw_payload=payload, processed=False,
        )
        try:
            shipment = Shipment.objects.get(tracking_number=tracking_number)
            shipment.status = new_status
            shipment.save(update_fields=['status'])
            if new_status == 'Delivered':
                from apps.payments.tasks import release_escrow
                from apps.payments.models import Escrow
                for escrow in Escrow.objects.filter(payment__order=shipment.order, status='held'):
                    release_escrow.apply_async(args=[str(escrow.id)])
            CourierWebhookLog.objects.filter(
                courier=courier, tracking_number=tracking_number, processed=False
            ).update(processed=True)
        except Shipment.DoesNotExist:
            pass
        return Response({'status': 'ok'})


@extend_schema(request=ShippingRateSerializer, responses={200: None})
@extend_schema(request=None, responses={200: None})
class ShippingRateView(APIView):
    """POST /api/v1/logistics/rates/"""
    permission_classes = [AllowAny]

    def post(self, request):
        from concurrent.futures import ThreadPoolExecutor
        couriers = ['tcs', 'leopards', 'fedex']
        results = []
        def get_rate(courier):
            try:
                adapter = get_adapter(courier)
                origin = request.data.get('origin', {}) or {'city': request.data.get('origin_city', '')}
                destination = request.data.get('destination', {}) or {'city': request.data.get('destination_city', '')}
                package = request.data.get('package', {}) or {'weight_kg': request.data.get('weight_kg', 1)}
                return adapter.get_rates(origin, destination, package)
            except Exception as e:
                return {'courier': courier, 'error': str(e), 'success': False}
        with ThreadPoolExecutor(max_workers=3) as ex:
            futures = {ex.submit(get_rate, c): c for c in couriers}
            for future in futures:
                try:
                    r = future.result(timeout=10)
                    if isinstance(r, dict):
                        r['courier'] = futures[future]
                        results.append(r)
                except Exception:
                    pass
        results.sort(key=lambda x: x.get('rate', 9999))
        return Response({'success': True, 'data': results})
