"""MarketHub Product Filters — FR-BUY-002 complete."""
import django_filters
from django.db.models import Avg
from .models import Product, Category


class ProductFilter(django_filters.FilterSet):
    min_price = django_filters.NumberFilter(field_name='price', lookup_expr='gte')
    max_price = django_filters.NumberFilter(field_name='price', lookup_expr='lte')
    min_rating = django_filters.NumberFilter(method='filter_min_rating')
    category = django_filters.ModelChoiceFilter(queryset=Category.objects.filter(is_active=True))
    category_slug = django_filters.CharFilter(field_name='category__slug', lookup_expr='exact')
    in_stock = django_filters.BooleanFilter(method='filter_in_stock')
    on_sale = django_filters.BooleanFilter(method='filter_on_sale')
    currency = django_filters.CharFilter(field_name='currency', lookup_expr='exact')
    seller = django_filters.UUIDFilter(field_name='seller__id')
    brand = django_filters.CharFilter(field_name='brand', lookup_expr='icontains')
    shipping_location = django_filters.CharFilter(field_name='shipping_location', lookup_expr='icontains')
    discount = django_filters.BooleanFilter(method='filter_on_sale')

    class Meta:
        model = Product
        fields = ['category', 'currency', 'seller', 'brand', 'shipping_location']

    def filter_in_stock(self, queryset, name, value):
        if value:
            return queryset.filter(stock__gt=0)
        return queryset.filter(stock=0)

    def filter_on_sale(self, queryset, name, value):
        from django.utils import timezone
        from django.db.models import Q
        now = timezone.now()
        if value:
            return queryset.filter(discount_pct__gt=0).filter(
                Q(sale_start__isnull=True) | Q(sale_start__lte=now)
            ).filter(
                Q(sale_end__isnull=True) | Q(sale_end__gte=now)
            ).order_by('-discount_pct')
        return queryset

    def filter_min_rating(self, queryset, name, value):
        return queryset.annotate(avg_rating=Avg('reviews__rating')).filter(avg_rating__gte=value)
