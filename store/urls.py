from django.urls import path
from . import views

urlpatterns = [
    path('', views.storefront, name='home'),
    path('shop/', views.storefront, name='shop'),
    path('about/', views.about_view, name='about'),
    path('contact/', views.contact_view, name='contact'),
    path('track/', views.track_order_view, name='track_order'),
    path('product/<slug:slug>/', views.product_detail, name='product_detail'),
    path('cart/', views.cart_view, name='cart'),
    path('cart/add/<slug:slug>/', views.add_to_cart, name='add_to_cart'),
    path('cart/update/<int:pk>/', views.update_cart, name='update_cart'),
    path('cart/promo/', views.apply_promo, name='apply_promo'),
    path('checkout/', views.checkout_view, name='checkout'),
    path('order/<int:pk>/done/', views.order_done, name='order_done'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('account/', views.account_view, name='account'),

    # Admin CRUD Dashboard
    path('dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('dashboard/product/add/', views.admin_product_form, name='admin_product_add'),
    path('dashboard/product/<int:pk>/edit/', views.admin_product_form, name='admin_product_edit'),
    path('dashboard/product/<int:pk>/delete/', views.admin_product_delete, name='admin_product_delete'),
    path('dashboard/product/<int:pk>/stock/', views.admin_product_stock, name='admin_product_stock'),
    path('dashboard/order/<int:pk>/status/', views.admin_order_status, name='admin_order_status'),
    path('dashboard/coupon/add/', views.admin_coupon_create, name='admin_coupon_add'),
    path('dashboard/coupon/<int:pk>/delete/', views.admin_coupon_delete, name='admin_coupon_delete'),
]
