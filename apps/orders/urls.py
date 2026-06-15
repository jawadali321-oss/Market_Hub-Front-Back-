from django.urls import path
from .views import (
    CartView, CartItemView, CartMergeView,
    CouponListView, CouponValidateView, CheckoutView, OrderViewSet,
    OrderStatusUpdateView, OrderCancelView, ReturnRequestView,
    BatchOrderConfirmView,
)

urlpatterns = [
    # Cart
    path('cart/', CartView.as_view(), name='cart'),
    path('cart/items/', CartItemView.as_view(), name='cart-items'),
    path('cart/items/<int:pk>/', CartItemView.as_view(), name='cart-item-detail'),
    path('cart/merge/', CartMergeView.as_view(), name='cart-merge'),
    # Coupon + Checkout
    path('payments/coupons/', CouponListView.as_view(), name='coupon-list'),
    path('payments/coupons/validate/', CouponValidateView.as_view(), name='coupon-validate'),
    path('checkout/', CheckoutView.as_view(), name='checkout'),
    # Orders — batch-confirm MUST come before <uuid:pk> or Django never matches it
    path('orders/', OrderViewSet.as_view(), name='order-list'),
    path('orders/batch-confirm/', BatchOrderConfirmView.as_view(), name='order-batch-confirm'),
    path('orders/<uuid:pk>/', OrderViewSet.as_view(), name='order-detail'),
    path('orders/<uuid:pk>/status/', OrderStatusUpdateView.as_view(), name='order-status'),
    path('orders/<uuid:pk>/cancel/', OrderCancelView.as_view(), name='order-cancel'),
    path('orders/<uuid:pk>/return/', ReturnRequestView.as_view(), name='order-return'),
]
