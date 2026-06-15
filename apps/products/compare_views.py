"""
FR-BUY-006: Product Comparison.
GET /api/v1/products/compare/?ids=uuid1,uuid2,uuid3,uuid4
Returns up to 4 products with all attributes side-by-side for comparison.
"""
import logging
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Product

logger = logging.getLogger(__name__)

MAX_COMPARE = 4


class ProductCompareView(APIView):
    """
    GET /api/v1/products/compare/?ids=<uuid>,<uuid>,<uuid>,<uuid>
    Returns up to 4 products with full attribute comparison data.
    Response shape matches SRS §4.3.1 FR-BUY-006.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        ids_param = request.query_params.get('ids', '')
        if not ids_param:
            return Response(
                {'success': False, 'data': None,
                 'error': 'Provide ?ids=uuid1,uuid2 (up to 4).', 'pagination': None},
                status=400,
            )

        raw_ids = [i.strip() for i in ids_param.split(',') if i.strip()]
        if len(raw_ids) > MAX_COMPARE:
            return Response(
                {'success': False, 'data': None,
                 'error': f'Maximum {MAX_COMPARE} products can be compared at once.',
                 'pagination': None},
                status=400,
            )
        if len(raw_ids) < 2:
            return Response(
                {'success': False, 'data': None,
                 'error': 'Provide at least 2 product IDs to compare.',
                 'pagination': None},
                status=400,
            )

        products = Product.objects.filter(
            id__in=raw_ids, is_active=True
        ).select_related('category', 'seller__seller_profile').prefetch_related(
            'images', 'variants'
        )

        if not products.exists():
            return Response(
                {'success': False, 'data': None,
                 'error': 'No matching active products found.', 'pagination': None},
                status=404,
            )

        comparison = []
        for product in products:
            primary_image = product.images.filter(is_primary=True).first()
            comparison.append({
                'id': str(product.id),
                'title': product.title,
                'category': product.category.name if product.category else None,
                'price': str(product.price),
                'current_price': str(product.current_price),
                'currency': product.currency,
                'discount_pct': str(product.discount_pct),
                'is_on_sale': product.is_on_sale,
                'stock': product.stock,
                'rating_avg': None,  # computed by reviews app signal
                'description': product.description,
                'weight_kg': str(product.weight_kg),
                'dimensions_cm': {
                    'length': str(product.length_cm),
                    'width': str(product.width_cm),
                    'height': str(product.height_cm),
                },
                'primary_image': primary_image.cdn_url if primary_image else None,
                'variants': [
                    {
                        'sku': v.sku,
                        'attributes': v.attributes,
                        'stock': v.stock,
                        'price_override': str(v.price_override) if v.price_override else None,
                    }
                    for v in product.variants.filter(is_active=True)
                ],
                'seller': {
                    'store_name': (
                        product.seller.seller_profile.store_name
                        if hasattr(product.seller, 'seller_profile') else product.seller.email
                    ),
                    'reputation_score': (
                        str(product.seller.seller_profile.reputation_score)
                        if hasattr(product.seller, 'seller_profile') else '0'
                    ),
                },
            })

        return Response({
            'success': True,
            'data': {
                'count': len(comparison),
                'products': comparison,
            },
            'error': None,
            'pagination': None,
        })
