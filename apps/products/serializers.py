"""
MarketHub Product Serializers.
"""
from rest_framework import serializers
from .models import Category, Product, ProductImage, ProductVariant


class CategorySerializer(serializers.ModelSerializer):
    children = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ['id', 'name', 'slug', 'level', 'icon_url', 'display_order', 'is_active', 'children']

    def get_children(self, obj):
        children = obj.children.filter(is_active=True)
        return CategorySerializer(children, many=True).data


class CategoryWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['name', 'parent', 'icon_url', 'display_order', 'is_active']


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ['id', 'url', 'cdn_url', 'is_primary', 'display_order']


class ProductVariantSerializer(serializers.ModelSerializer):
    effective_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = ProductVariant
        fields = ['id', 'sku', 'attributes', 'stock', 'price_override', 'effective_price', 'is_active']


class ProductListSerializer(serializers.ModelSerializer):
    primary_image = serializers.CharField(read_only=True)
    current_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    is_on_sale = serializers.BooleanField(read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)
    avg_rating = serializers.FloatField(read_only=True, default=0)

    class Meta:
        model = Product
        fields = [
            'id', 'title', 'price', 'current_price', 'currency', 'discount_pct',
            'is_on_sale', 'stock', 'is_active', 'primary_image',
            'category', 'category_name', 'view_count', 'created_at', 'avg_rating'
        ]


class ProductDetailSerializer(serializers.ModelSerializer):
    images = ProductImageSerializer(many=True, read_only=True)
    variants = ProductVariantSerializer(many=True, read_only=True)
    current_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    is_on_sale = serializers.BooleanField(read_only=True)
    seller_name = serializers.CharField(source='seller.display_name', read_only=True)
    seller_id = serializers.CharField(source='seller.id', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)
    avg_rating = serializers.FloatField(read_only=True, default=0)

    class Meta:
        model = Product
        fields = [
            'id', 'title', 'description', 'price', 'current_price', 'currency',
            'compare_at_price', 'discount_pct', 'is_on_sale', 'sale_start', 'sale_end',
            'stock', 'is_active', 'weight_kg', 'length_cm', 'width_cm', 'height_cm',
            'view_count', 'images', 'variants', 'seller_id', 'seller_name',
            'category', 'category_name', 'created_at', 'updated_at', 'avg_rating'
        ]


class ProductWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = [
            'title', 'description', 'category', 'price', 'currency',
            'compare_at_price', 'discount_pct', 'sale_start', 'sale_end',
            'stock', 'weight_kg', 'length_cm', 'width_cm', 'height_cm', 'is_active'
        ]

    def validate_stock(self, value):
        if value < 0:
            raise serializers.ValidationError("Stock cannot be negative.")
        return value

    def validate_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Price must be greater than zero.")
        return value


class BulkUploadSerializer(serializers.Serializer):
    file = serializers.FileField()

    def validate_file(self, value):
        if not value.name.endswith('.csv'):
            raise serializers.ValidationError("Only CSV files are accepted.")
        if value.size > 10 * 1024 * 1024:  # 10MB
            raise serializers.ValidationError("File too large. Max 10MB.")
        return value
