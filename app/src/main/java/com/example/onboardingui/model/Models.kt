package com.example.onboardingui.model

import com.google.gson.annotations.SerializedName

data class ApiResponse<T>(
    val success: Boolean,
    val data: T?,
    val error: String?,
    val message: String?,
    val pagination: Pagination?
)

data class Pagination(
    val page: Int,
    @SerializedName("page_size") val pageSize: Int,
    val total: Int,
    @SerializedName("total_pages") val totalPages: Int,
    @SerializedName("has_next") val hasNext: Boolean,
    @SerializedName("has_previous") val hasPrevious: Boolean
)

data class RegisterRequest(
    val email: String,
    val password: String,
    @SerializedName("password_confirm") val passwordConfirm: String,
    @SerializedName("display_name") val displayName: String,
    val role: String = "buyer"
)

data class RegisterData(
    @SerializedName("user_id") val userId: String
)

data class LoginRequest(
    val email: String,
    val password: String,
    @SerializedName("totp_code") val totpCode: String? = null
)

data class LoginData(
    @SerializedName("access_token") val accessToken: String,
    @SerializedName("refresh_token") val refreshToken: String? = null,
    val user: UserData
)

data class UserData(
    val id: String,
    val email: String,
    @SerializedName("display_name") val displayName: String,
    @SerializedName("avatar_url") val avatarUrl: String?,
    val role: String,
    @SerializedName("is_verified") val isVerified: Boolean,
    @SerializedName("is_2fa_enabled") val is2faEnabled: Boolean,
    @SerializedName("kyc_status") val kycStatus: String,
    val language: String,
    @SerializedName("font_size") val fontSize: String,
    @SerializedName("high_contrast") val highContrast: Boolean,
    @SerializedName("screen_reader") val screenReader: Boolean,
    @SerializedName("reduce_motion") val reduceMotion: Boolean,
    @SerializedName("image_url") val imageUrl: String? = null,
    @SerializedName("created_at") val createdAt: String,
    @SerializedName("has_seller_profile") val hasSellerProfile: Boolean
)

data class UpdateProfileRequest(
    @SerializedName("display_name") val displayName: String? = null,
    @SerializedName("avatar_url") val avatarUrl: String? = null,
    val language: String? = null,
    @SerializedName("font_size") val fontSize: String? = null,
    @SerializedName("high_contrast") val highContrast: Boolean? = null,
    @SerializedName("screen_reader") val screenReader: Boolean? = null,
    @SerializedName("reduce_motion") val reduceMotion: Boolean? = null
)

data class UserAddress(
    val id: Int,
    val label: String?,
    val street: String,
    val city: String,
    val state: String?,
    val country: String,
    @SerializedName("postal_code") val postalCode: String,
    @SerializedName("is_default") val isDefault: Boolean
)

data class AddressRequest(
    val label: String? = null,
    val street: String,
    val city: String,
    val state: String? = null,
    val country: String,
    @SerializedName("postal_code") val postalCode: String,
    @SerializedName("is_default") val isDefault: Boolean = false
)

data class KycData(
    @SerializedName("kyc_status") val kycStatus: String
)

data class CategoryItem(
    val id: Int,
    val name: String,
    val slug: String,
    val level: Int,
    @SerializedName("icon_url") val iconUrl: String?,
    @SerializedName("display_order") val displayOrder: Int,
    @SerializedName("is_active") val isActive: Boolean,
    val children: List<CategoryItem>
)

data class ProductItem(
    val id: String,
    val title: String,
    val price: String,
    @SerializedName("current_price") val currentPrice: String,
    val currency: String,
    @SerializedName("discount_pct") val discountPct: String,
    @SerializedName("is_on_sale") val isOnSale: Boolean,
    val stock: Int,
    @SerializedName("is_active") val isActive: Boolean,
    @SerializedName("primary_image") val primaryImage: String?,
    val category: Int,
    @SerializedName("category_name") val categoryName: String?,
    @SerializedName("view_count") val viewCount: Int,
    @SerializedName("image_url") val imageUrl: String? = null,
    @SerializedName("created_at") val createdAt: String
)

data class ProductDetail(
    val id: String,
    val title: String,
    val description: String?,
    val price: String,
    @SerializedName("current_price") val currentPrice: String,
    val currency: String,
    @SerializedName("compare_at_price") val compareAtPrice: String?,
    @SerializedName("discount_pct") val discountPct: String,
    @SerializedName("is_on_sale") val isOnSale: Boolean,
    @SerializedName("sale_start") val saleStart: String?,
    @SerializedName("sale_end") val saleEnd: String?,
    val stock: Int,
    @SerializedName("is_active") val isActive: Boolean,
    @SerializedName("weight_kg") val weightKg: String?,
    @SerializedName("length_cm") val lengthCm: String?,
    @SerializedName("width_cm") val widthCm: String?,
    @SerializedName("height_cm") val heightCm: String?,
    @SerializedName("view_count") val viewCount: Int,
    val images: List<ProductImage>?,
    val variants: List<ProductVariant>?,
    @SerializedName("seller_id") val sellerId: String?,
    @SerializedName("seller_name") val sellerName: String?,
    val category: Int,
    @SerializedName("category_name") val categoryName: String?,
    @SerializedName("image_url") val imageUrl: String? = null,
    @SerializedName("created_at") val createdAt: String,
    @SerializedName("updated_at") val updatedAt: String?
)

data class ProductImage(
    val id: Int,
    val url: String,
    @SerializedName("cdn_url") val cdnUrl: String?,
    @SerializedName("is_primary") val isPrimary: Boolean,
    @SerializedName("display_order") val displayOrder: Int
)

data class ProductVariant(
    val id: String,
    val sku: String?,
    val attributes: Map<String, String>?,
    val stock: Int,
    @SerializedName("price_override") val priceOverride: String?,
    @SerializedName("effective_price") val effectivePrice: String,
    @SerializedName("is_active") val isActive: Boolean
)

data class CreateProductRequest(
    val title: String,
    val description: String,
    val category: Int,
    val price: String,
    val currency: String = "PKR",
    @SerializedName("compare_at_price") val compareAtPrice: String? = null,
    @SerializedName("discount_pct") val discountPct: String? = null,
    val stock: Int,
    @SerializedName("is_active") val isActive: Boolean = true
)

data class ReviewItem(
    val id: Int,
    val product: String,
    val buyer: String,
    @SerializedName("buyer_name") val buyerName: String?,
    val order: String?,
    val rating: Int,
    val body: String?,
    @SerializedName("photo_urls") val photoUrls: List<String>?,
    @SerializedName("seller_reply") val sellerReply: String?,
    @SerializedName("reply_created_at") val replyCreatedAt: String?,
    @SerializedName("is_flagged") val isFlagged: Boolean,
    @SerializedName("helpful_count") val helpfulCount: Int,
    @SerializedName("is_verified_purchase") val isVerifiedPurchase: Boolean,
    @SerializedName("image_url") val imageUrl: String? = null,
    @SerializedName("created_at") val createdAt: String
)

data class ReviewCreateRequest(
    @SerializedName("order_id") val orderId: String,
    val rating: Int,
    val body: String? = null,
    @SerializedName("photo_urls") val photoUrls: List<String> = emptyList()
)

data class CartData(
    val id: String,
    val items: List<CartItem>,
    val total: String,
    @SerializedName("item_count") val itemCount: Int,
    @SerializedName("updated_at") val updatedAt: String
)

data class CartItem(
    val id: Int,
    val product: String,
    @SerializedName("product_title") val productTitle: String,
    @SerializedName("product_image") val productImage: String?,
    val variant: String?,
    val sku: String?,
    val quantity: Int,
    @SerializedName("unit_price") val unitPrice: String,
    val subtotal: String
)

data class AddToCartRequest(
    @SerializedName("product_id") val productId: String,
    @SerializedName("variant_id") val variantId: String? = null,
    val quantity: Int
)

data class UpdateCartRequest(
    val quantity: Int
)

data class CheckoutRequest(
    @SerializedName("shipping_address") val shippingAddress: Map<String, String>,
    @SerializedName("coupon_code") val couponCode: String? = null,
    val currency: String = "PKR",
    @SerializedName("payment_method") val paymentMethod: String = "cod",
    @SerializedName("shipping_cost") val shippingCost: String = "0.00",
    @SerializedName("tax_amount") val taxAmount: String = "0.00"
)

data class CheckoutData(
    @SerializedName("order_id") val orderId: String,
    @SerializedName("client_secret") val clientSecret: String?,
    @SerializedName("total_amount") val totalAmount: String,
    val currency: String
)

data class OrderListItem(
    val id: String,
    val status: String,
    @SerializedName("total_amount") val totalAmount: String,
    val currency: String,
    @SerializedName("item_count") val itemCount: Int,
    @SerializedName("image_url") val imageUrl: String? = null,
    @SerializedName("created_at") val createdAt: String
)

data class OrderDetail(
    val id: String,
    val status: String,
    val subtotal: String,
    @SerializedName("shipping_cost") val shippingCost: String,
    @SerializedName("discount_amount") val discountAmount: String,
    @SerializedName("tax_amount") val taxAmount: String,
    @SerializedName("total_amount") val totalAmount: String,
    val currency: String,
    @SerializedName("shipping_address") val shippingAddress: Map<String, String>?,
    @SerializedName("payment_intent_id") val paymentIntentId: String?,
    @SerializedName("coupon_code") val couponCode: String?,
    val items: List<OrderLineItem>,
    @SerializedName("image_url") val imageUrl: String? = null,
    @SerializedName("created_at") val createdAt: String,
    @SerializedName("confirmed_at") val confirmedAt: String?,
    @SerializedName("shipped_at") val shippedAt: String?,
    @SerializedName("delivered_at") val deliveredAt: String?,
    @SerializedName("cancelled_at") val cancelledAt: String?
)

data class OrderLineItem(
    val id: Int,
    val product: String,
    val variant: String?,
    val quantity: Int,
    @SerializedName("unit_price") val unitPrice: String,
    val subtotal: String,
    @SerializedName("seller_id") val sellerId: String?,
    @SerializedName("product_snapshot") val productSnapshot: Map<String, String?>?
)

data class ReturnRequest(
    val reason: String
)

data class NotificationItem(
    val id: Int,
    val type: String?,
    val title: String?,
    val body: String?,
    @SerializedName("is_read") val isRead: Boolean,
    @SerializedName("deep_link") val deepLink: String?,
    @SerializedName("image_url") val imageUrl: String? = null,
    @SerializedName("created_at") val createdAt: String
)

data class SellerDashboard(
    @SerializedName("revenue_today") val revenueToday: String,
    @SerializedName("revenue_week") val revenueWeek: String,
    @SerializedName("revenue_month") val revenueMonth: String,
    @SerializedName("orders_today") val ordersToday: Int,
    @SerializedName("pending_orders") val pendingOrders: Int,
    @SerializedName("top_5_products") val top5Products: List<TopProduct>,
    @SerializedName("low_stock_alerts") val lowStockAlerts: List<LowStockProduct>
)

data class TopProduct(
    val id: String,
    val title: String,
    @SerializedName("units_sold") val unitsSold: Int,
    val revenue: String
)

data class LowStockProduct(
    val id: String,
    val title: String,
    val stock: Int,
    @SerializedName("low_stock_threshold") val lowStockThreshold: Int
)

data class AnalyticsItem(
    val date: String,
    val revenue: String,
    @SerializedName("order_count") val orderCount: Int
)

data class InventoryProduct(
    val id: String,
    val title: String,
    val stock: Int,
    @SerializedName("is_active") val isActive: Boolean,
    val price: String,
    val currency: String
)

data class PayoutItem(
    val id: String,
    val amount: String,
    val currency: String,
    val gateway: String,
    @SerializedName("gateway_ref") val gatewayRef: String?,
    val status: String,
    @SerializedName("scheduled_date") val scheduledDate: String?,
    @SerializedName("processed_at") val processedAt: String?
)

data class SavedPaymentMethod(
    val id: String,
    @SerializedName("stripe_payment_method_id") val stripePaymentMethodId: String,
    @SerializedName("card_brand") val cardBrand: String?,
    @SerializedName("card_last4") val cardLast4: String?,
    @SerializedName("card_exp_month") val cardExpMonth: Int?,
    @SerializedName("card_exp_year") val cardExpYear: Int?,
    @SerializedName("is_default") val isDefault: Boolean,
    @SerializedName("image_url") val imageUrl: String? = null,
    @SerializedName("created_at") val createdAt: String
)

data class LogisticsRequest(
    @SerializedName("weight_kg") val weightKg: Double,
    @SerializedName("origin_city") val originCity: String,
    @SerializedName("destination_city") val destinationCity: String
)

data class LogoutRequest(
    @SerializedName("refresh_token") val refreshToken: String = ""
)
