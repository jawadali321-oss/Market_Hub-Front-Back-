"""
FR-SELL-017: Buyer Geographic Heatmap.
GET /api/v1/seller/heatmap/?category_id=<int>  (category optional)
Returns buyer geographic distribution (city/country) derived from
order shipping_address JSON for the requesting seller's products.
ORM-only — no raw SQL.
"""
import logging
from collections import Counter

from django.db.models import Count
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.permissions import IsSeller
from apps.orders.models import Order, OrderItem

logger = logging.getLogger(__name__)


class GeographicHeatmapView(APIView):
    """
    GET /api/v1/seller/heatmap/
    Optional ?category_id=<int> to filter by product category.

    Response:
    {
      "by_city":    [{"city": "Lahore", "country": "Pakistan", "orders": 42}, ...],
      "by_country": [{"country": "Pakistan", "orders": 120}, ...],
      "total_orders": 165
    }
    """
    permission_classes = [IsSeller]

    def get(self, request):
        category_id = request.query_params.get('category_id')

        # Get all delivered/shipped orders for this seller's products
        order_items_qs = OrderItem.objects.filter(
            seller_id=request.user.id,
            order__status__in=['delivered', 'shipped', 'confirmed', 'processing'],
        ).select_related('order')

        if category_id:
            order_items_qs = order_items_qs.filter(
                product__category_id=category_id
            )

        # Extract shipping addresses from denormalised order JSON
        city_counter = Counter()
        country_counter = Counter()
        seen_orders = set()

        for item in order_items_qs:
            order_id = item.order_id
            if order_id in seen_orders:
                continue
            seen_orders.add(order_id)

            addr = item.order.shipping_address or {}
            city = addr.get('city', 'Unknown')
            country = addr.get('country', 'Unknown')

            city_key = (city, country)
            city_counter[city_key] += 1
            country_counter[country] += 1

        by_city = [
            {'city': city, 'country': country, 'orders': count}
            for (city, country), count in city_counter.most_common(50)
        ]
        by_country = [
            {'country': country, 'orders': count}
            for country, count in country_counter.most_common(20)
        ]

        return Response({
            'success': True,
            'data': {
                'by_city': by_city,
                'by_country': by_country,
                'total_orders': len(seen_orders),
            },
            'error': None,
            'pagination': None,
        })
