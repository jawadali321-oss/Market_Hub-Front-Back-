"""
MarketHub Product URLs.
Includes product comparison endpoint (FR-BUY-006).
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import CategoryViewSet, ProductViewSet
from .compare_views import ProductCompareView

router = DefaultRouter()
router.register(r'categories', CategoryViewSet, basename='category')
router.register(r'products', ProductViewSet, basename='product')

urlpatterns = [
    # FR-BUY-006: Product comparison (must be BEFORE router to avoid UUID conflict)
    path('products/compare/', ProductCompareView.as_view(), name='product-compare'),
    path('', include(router.urls)),
]
