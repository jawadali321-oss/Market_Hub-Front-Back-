package com.example.onboardingui.network

import com.example.onboardingui.model.*
import okhttp3.MultipartBody
import okhttp3.RequestBody
import retrofit2.Response
import retrofit2.http.*

interface ApiService {

    // ── Auth ────────────────────────────────────────────────
    @POST("auth/register/")
    suspend fun register(@Body body: RegisterRequest): Response<ApiResponse<RegisterData>>

    @POST("auth/login/")
    suspend fun login(@Body body: LoginRequest): Response<ApiResponse<LoginData>>

    @GET("auth/oauth/google/")
    suspend fun getGoogleAuthUrl(): Response<ApiResponse<Map<String, Any>>>

    @POST("auth/logout/")
    suspend fun logout(@Body body: LogoutRequest): Response<ApiResponse<Any>>

    @GET("auth/me/")
    suspend fun getProfile(): Response<ApiResponse<UserData>>

    @PATCH("auth/me/")
    suspend fun updateProfile(@Body body: UpdateProfileRequest): Response<ApiResponse<UserData>>

    @GET("auth/addresses/")
    suspend fun getAddresses(): Response<ApiResponse<List<UserAddress>>>

    @POST("auth/addresses/")
    suspend fun addAddress(@Body body: AddressRequest): Response<ApiResponse<UserAddress>>

    @Multipart
    @POST("auth/kyc/upload/")
    suspend fun uploadKyc(
        @Part document: MultipartBody.Part,
        @Part("document_type") docType: RequestBody
    ): Response<ApiResponse<KycData>>

    // ── Categories ──────────────────────────────────────────
    @GET("categories/")
    suspend fun getCategories(): Response<ApiResponse<List<CategoryItem>>>

    // ── Products ────────────────────────────────────────────
    @GET("products/")
    suspend fun getProducts(
        @Query("search") search: String? = null,
        @Query("category") category: Int? = null,
        @Query("min_price") minPrice: String? = null,
        @Query("max_price") maxPrice: String? = null,
        @Query("page") page: Int = 1
    ): Response<ApiResponse<List<ProductItem>>>

    @GET("products/{id}/")
    suspend fun getProduct(@Path("id") id: String): Response<ApiResponse<ProductDetail>>

    @POST("products/")
    suspend fun createProduct(@Body body: CreateProductRequest): Response<ApiResponse<ProductDetail>>

    @GET("products/{id}/reviews/")
    suspend fun getReviews(@Path("id") id: String): Response<ApiResponse<List<ReviewItem>>>

    @POST("products/{id}/reviews/")
    suspend fun createReview(
        @Path("id") id: String,
        @Body body: ReviewCreateRequest
    ): Response<ApiResponse<ReviewItem>>

    // ── Cart ────────────────────────────────────────────────
    @GET("cart/")
    suspend fun getCart(): Response<ApiResponse<CartData>>

    @POST("cart/items/")
    suspend fun addToCart(@Body body: AddToCartRequest): Response<ApiResponse<CartItem>>

    @PATCH("cart/items/{id}/")
    suspend fun updateCartItem(
        @Path("id") id: Int,
        @Body body: UpdateCartRequest
    ): Response<ApiResponse<CartItem>>

    @DELETE("cart/items/{id}/")
    suspend fun removeCartItem(@Path("id") id: Int): Response<ApiResponse<Any>>

    // ── Checkout ────────────────────────────────────────────
    @POST("checkout/")
    suspend fun checkout(@Body body: CheckoutRequest): Response<ApiResponse<CheckoutData>>

    // ── Orders ──────────────────────────────────────────────
    @GET("orders/")
    suspend fun getOrders(): Response<ApiResponse<List<OrderListItem>>>

    @GET("orders/{id}/")
    suspend fun getOrder(@Path("id") id: String): Response<ApiResponse<OrderDetail>>

    @POST("orders/{id}/cancel/")
    suspend fun cancelOrder(@Path("id") id: String): Response<ApiResponse<Any>>

    @POST("orders/{id}/return/")
    suspend fun returnOrder(
        @Path("id") id: String,
        @Body body: ReturnRequest
    ): Response<ApiResponse<Any>>

    // ── Notifications ───────────────────────────────────────
    @GET("notifications/")
    suspend fun getNotifications(): Response<ApiResponse<List<NotificationItem>>>

    @PATCH("notifications/{id}/read/")
    suspend fun markRead(@Path("id") id: Int): Response<ApiResponse<Any>>

    @POST("notifications/read-all/")
    suspend fun markAllRead(): Response<ApiResponse<Any>>

    // ── Seller ──────────────────────────────────────────────
    @GET("seller/dashboard/")
    suspend fun getSellerDashboard(): Response<ApiResponse<SellerDashboard>>

    @GET("seller/analytics/")
    suspend fun getSellerAnalytics(): Response<ApiResponse<List<AnalyticsItem>>>

    @GET("seller/inventory/")
    suspend fun getSellerInventory(): Response<ApiResponse<List<InventoryProduct>>>

    @GET("seller/payouts/")
    suspend fun getPayouts(): Response<ApiResponse<List<PayoutItem>>>

    // ── Payments ────────────────────────────────────────────
    @GET("payments/methods/")
    suspend fun getPaymentMethods(): Response<ApiResponse<List<SavedPaymentMethod>>>

    // ── Logistics ───────────────────────────────────────────
    @POST("logistics/rates/")
    suspend fun getLogisticsRates(@Body body: LogisticsRequest): Response<ApiResponse<Any>>
}
