import os

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path
from marketplace import catalog, notifications, reviews, views

urlpatterns = [
    path("", views.page),
    path("seller/", views.page),
    path("catalog/", catalog.catalog_page),
    path("astana/florists/", catalog.astana_florists_page),
    path("terms/", views.legal_page, {"document": "terms"}),
    path("privacy/", views.legal_page, {"document": "privacy"}),
    path("admin/login/", views.admin_login),
    path("admin/", admin.site.urls),
    path("api/bootstrap/", views.bootstrap),
    path("api/account/<str:action>/", views.account),
    path("api/catalog/", catalog.listing),
    path("api/cart/products/", catalog.cart_products),
    path("products/<int:pk>/", catalog.product_page),
    path("shops/<int:pk>/", catalog.shop_page),
    path("cities/<int:pk>/", catalog.city_page),
    path("api/orders/", views.orders),
    path("api/notifications/", notifications.notifications),
    path("api/orders/<uuid:order_id>/review/", views.buyer_review),
    path("api/reviews/<int:review_id>/photo/", reviews.review_photo, name="review-photo"),
    path("api/orders/<uuid:order_id>/bouquet-photo/", views.order_bouquet_photo),
    path("api/orders/<uuid:order_id>/cancel/", views.cancel_order),
    path("api/seller/", views.seller),
    path("api/seller/application/", views.seller_application),
    path("api/seller/shops/<int:shop_id>/orders/", views.seller_shop_orders),
    path("api/seller/shops/<int:shop_id>/delivery/", views.seller_delivery),
    path("api/seller/shops/<int:shop_id>/social-links/", views.seller_social_links),
    path("api/seller/shops/<int:shop_id>/products/", views.seller_product),
    path("api/seller/shops/<int:shop_id>/products/<int:product_id>/translate/", views.seller_refresh_translations),
    path("api/seller/shops/<int:shop_id>/products/<int:product_id>/", views.seller_product),
    path("api/seller/orders/<uuid:order_id>/bouquet-photo/", views.seller_bouquet_photo),
    path("api/seller/orders/<uuid:order_id>/<str:action>/", views.seller_order),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif os.environ.get("VERCEL"):
    urlpatterns += [path("media/<path:name>", views.media_asset)]
