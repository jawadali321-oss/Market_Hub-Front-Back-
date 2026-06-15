"""
MarketHub Product Views.
ProductViewSet, CategoryViewSet, BulkUploadView, ProductImageView.
"""
import base64
import csv
import io
import logging
from django.db.models import F, Avg
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.contrib.postgres.search import SearchVector, SearchQuery, SearchRank
from django.core.cache import cache
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated, IsAdminUser, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from django_filters.rest_framework import DjangoFilterBackend

from apps.users.permissions import IsSeller, IsOwnerOrAdmin, IsVerifiedSeller
from .models import Category, Product, ProductImage, ProductVariant
from .serializers import (
    CategorySerializer, CategoryWriteSerializer,
    ProductListSerializer, ProductDetailSerializer, ProductWriteSerializer,
    ProductVariantSerializer, BulkUploadSerializer
)
from .filters import ProductFilter
from .tasks import process_product_image, update_product_search_vector

logger = logging.getLogger(__name__)


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.filter(parent=None, is_active=True).prefetch_related(
        'children__children__children'
    )
    filter_backends = [filters.SearchFilter]
    search_fields = ['name', 'slug']

    def get_serializer_class(self):
        if self.action in ['create', 'update', 'partial_update']:
            return CategoryWriteSerializer
        return CategorySerializer

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAuthenticated(), IsAdminUser()]
        return [AllowAny()]

    def list(self, request, *args, **kwargs):
        # Cache category tree for 10 minutes
        cache_key = 'category_tree'
        data = cache.get(cache_key)
        if not data:
            qs = self.get_queryset()
            serializer = CategorySerializer(qs, many=True)
            data = serializer.data
            cache.set(cache_key, data, 600)
        return Response({'success': True, 'data': data})

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            p = self.paginator
            return Response({
                "success": True,
                "data": serializer.data,
                "error": None,
                "pagination": {
                    "page": p.page.number,
                    "page_size": p.get_page_size(request),
                    "total": p.page.paginator.count,
                    "total_pages": p.page.paginator.num_pages,
                    "has_next": p.page.has_next(),
                    "has_previous": p.page.has_previous(),
                }
            })
        serializer = self.get_serializer(qs, many=True)
        return Response({"success": True, "data": serializer.data, "error": None, "pagination": None})

    def perform_create(self, serializer):
        serializer.save()
        cache.delete('category_tree')

    def perform_update(self, serializer):
        serializer.save()
        cache.delete('category_tree')


class ProductViewSet(viewsets.ModelViewSet):
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = ProductFilter
    search_fields = ['title', 'description', 'category__name']
    ordering_fields = ['price', 'created_at', 'view_count', 'stock', 'discount_pct']
    ordering = ['-view_count', '-created_at']
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_serializer_class(self):
        if self.action == 'list':
            return ProductListSerializer
        if self.action == 'retrieve':
            return ProductDetailSerializer
        return ProductWriteSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'search']:
            return [AllowAny()]
        if self.action == 'create':
            return [IsAuthenticated(), IsVerifiedSeller()]
        return [IsAuthenticated(), IsOwnerOrAdmin()]

    def get_queryset(self):
        qs = Product.objects.filter(is_active=True).select_related(
            'seller', 'category'
        ).prefetch_related('images', 'variants').annotate(avg_rating=Avg('reviews__rating'))
        # Sellers can see their own inactive products
        if self.request.user.is_authenticated and hasattr(self.request.user, 'role'):
            if self.request.user.role == 'seller':
                if self.request.query_params.get('my_products'):
                    qs = Product.objects.filter(seller=self.request.user).select_related(
                        'seller', 'category'
                    ).prefetch_related('images', 'variants').annotate(avg_rating=Avg('reviews__rating'))
        return qs

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            p = self.paginator
            return Response({
                "success": True,
                "data": serializer.data,
                "error": None,
                "pagination": {
                    "page": p.page.number,
                    "page_size": p.get_page_size(request),
                    "total": p.page.paginator.count,
                    "total_pages": p.page.paginator.num_pages,
                    "has_next": p.page.has_next(),
                    "has_previous": p.page.has_previous(),
                }
            })
        serializer = self.get_serializer(qs, many=True)
        return Response({"success": True, "data": serializer.data, "error": None, "pagination": None})

    def perform_create(self, serializer):
        product = serializer.save(seller=self.request.user)
        # Async FTS vector update
        transaction.on_commit(lambda: update_product_search_vector.delay(str(product.id)))
        # Invalidate cache
        cache.delete_pattern('product_list_*') if hasattr(cache, 'delete_pattern') else None

    def perform_update(self, serializer):
        product = serializer.save()
        transaction.on_commit(lambda: update_product_search_vector.delay(str(product.id)))

    def destroy(self, request, *args, **kwargs):
        product = self.get_object()
        # Permission: only owner or admin
        if product.seller != request.user and not request.user.is_staff:
            return Response(
                {'success': False, 'error': 'You do not own this product.'},
                status=status.HTTP_403_FORBIDDEN
            )
        product.soft_delete()
        return Response({'success': True, 'data': None}, status=status.HTTP_204_NO_CONTENT)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        # Increment view count
        # Per-user unique view tracking
        user = request.user if request.user.is_authenticated else None
        ip = request.META.get('REMOTE_ADDR')
        session = request.session.session_key or ip
        from django.utils import timezone
        from .models import ProductView
        already_viewed = ProductView.objects.filter(
            product=instance,
            user=user if user else None,
            session_key=session if not user else None
        ).filter(
            viewed_at__gte=timezone.now() - timezone.timedelta(hours=24)
        ).exists()
        if not already_viewed:
            ProductView.objects.create(product=instance, user=user, session_key=session, ip_address=ip)
            Product.objects.filter(pk=instance.pk).update(view_count=F('view_count') + 1)
        serializer = self.get_serializer(instance)
        return Response({'success': True, 'data': serializer.data})

    @action(detail=False, methods=['get'], permission_classes=[AllowAny])
    def search(self, request):
        """Advanced FTS search with ranking."""
        q = request.query_params.get('q', '').strip()
        if not q:
            return Response({'success': False, 'error': 'Query parameter `q` required.'}, status=400)

        search_query = SearchQuery(q, config='english')
        search_vector = SearchVector('title', weight='A', config='english') + \
                        SearchVector('description', weight='B', config='english')

        qs = Product.objects.filter(is_active=True).annotate(
            rank=SearchRank(search_vector, search_query)
        ).filter(rank__gte=0.01).order_by('-rank').select_related(
            'category'
        ).prefetch_related('images')

        # Apply additional filters
        filterset = ProductFilter(request.query_params, queryset=qs)
        qs = filterset.qs

        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = ProductListSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = ProductListSerializer(qs, many=True)
        return Response({'success': True, 'data': serializer.data})

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated, IsSeller],
            parser_classes=[MultiPartParser])
    def images(self, request, pk=None):
        """Upload product images (max 10). Celery converts to WebP."""
        product = self.get_object()
        if product.seller != request.user:
            return Response({'success': False, 'error': 'Not your product.'}, status=403)

        existing_count = product.images.count()
        files = request.FILES.getlist('images')

        if not files:
            return Response({'success': False, 'error': 'No images provided.'}, status=400)
        if existing_count + len(files) > 10:
            return Response(
                {'success': False, 'error': f'Max 10 images. Currently {existing_count}.'},
                status=400
            )

        results = []
        for i, f in enumerate(files):
            if f.size > 5 * 1024 * 1024:
                results.append({'file': f.name, 'error': 'File exceeds 5MB limit.'})
                continue
            # Save temp and queue Celery task
            img = ProductImage.objects.create(
                product=product,
                url=f'pending/{product.id}/{f.name}',
                cdn_url='',
                is_primary=(existing_count == 0 and i == 0),
                display_order=existing_count + i
            )
            # Read and base64-encode so the JSON task serializer can transport
            # binary data.  The task decodes it back to bytes before processing.
            file_b64 = base64.b64encode(f.read()).decode('ascii')
            process_product_image.delay(
                str(img.id), str(product.id), f.name, file_b64
            )
            results.append({'file': f.name, 'image_id': str(img.id), 'status': 'processing'})

        return Response({'success': True, 'data': results}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['delete'], permission_classes=[IsAuthenticated, IsSeller],
            url_path='images/(?P<img_id>[0-9]+)')
    def delete_image(self, request, pk=None, img_id=None):
        """DELETE /products/{id}/images/{img_id}/"""
        product = self.get_object()
        if product.seller != request.user:
            return Response({'success': False, 'error': 'Not your product.'}, status=403)
        try:
            from .models import ProductImage
            img = ProductImage.objects.get(id=img_id, product=product)
            img.delete()
            return Response(status=204)
        except ProductImage.DoesNotExist:
            return Response({'success': False, 'error': 'Image not found.'}, status=404)

    @action(detail=False, methods=['post'], permission_classes=[IsAuthenticated, IsSeller],
            parser_classes=[MultiPartParser])
    def bulk_upload(self, request):
        """CSV bulk product upload."""
        serializer = BulkUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'success': False, 'data': None, 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None}, status=400)

        csv_file = request.FILES['file']
        decoded = csv_file.read().decode('utf-8')
        reader = csv.DictReader(io.StringIO(decoded))

        required_fields = {'title', 'price', 'stock', 'category_id'}
        if not required_fields.issubset(set(reader.fieldnames or [])):
            return Response(
                {'success': False, 'error': f'CSV must contain: {required_fields}'},
                status=400
            )

        products_to_create = []
        errors = []

        for i, row in enumerate(reader, start=2):
            row_errors = []
            try:
                price = Decimal(str(row.get('price', '')))
                if price <= 0:
                    row_errors.append('Price must be > 0')
            except InvalidOperation:
                price = None
                row_errors.append('Invalid price')

            try:
                stock = int(row.get('stock', 0))
                if stock < 0:
                    row_errors.append('Stock cannot be negative')
            except ValueError:
                stock = 0
                row_errors.append('Invalid stock value')

            try:
                cat_id = int(row['category_id'])
                category = Category.objects.get(id=cat_id, is_active=True)
            except (ValueError, Category.DoesNotExist):
                category = None
                row_errors.append(f"Category {row.get('category_id')} not found")

            title = row.get('title', '').strip()
            if not title:
                row_errors.append('Title is required')

            if row_errors:
                errors.append({'row': i, 'errors': row_errors})
                continue

            products_to_create.append(Product(
                seller=request.user,
                category=category,
                title=title,
                description=row.get('description', ''),
                price=price,
                currency=row.get('currency', 'PKR'),
                stock=stock,
                is_active=True,
            ))

        created = []
        if products_to_create:
            with transaction.atomic():
                created = Product.objects.bulk_create(products_to_create)
            # Queue FTS updates
            for p in created:
                update_product_search_vector.delay(str(p.id))

        return Response({
            'success': True,
            'data': {
                'success_count': len(created),
                'error_count': len(errors),
                'errors': errors
            }
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'],
            permission_classes=[IsAuthenticated, IsSeller])
    def clone(self, request, pk=None):
        """FR-SELL-007: Duplicate a product listing."""
        original = self.get_object()
        if original.seller != request.user:
            return Response({'success': False, 'error': 'Not your product.'}, status=403)
        # Detach from DB identity
        original.pk = None
        original._state.adding = True
        original.title = f'Copy of {original.title}'
        original.is_active = False
        original.stock = 0
        original.view_count = 0
        original.search_vector = None
        original.save()
        from .serializers import ProductDetailSerializer
        return Response({'success': True, 'data': ProductDetailSerializer(original, context={'request': request}).data}, status=201)

