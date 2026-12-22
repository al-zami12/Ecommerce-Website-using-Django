from django.urls import path

from orders import views

app_name = 'orders'

urlpatterns = [
    path('checkout/', views.checkout, name='checkout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('create/', views.order_create, name='order_create'),
    path('<int:order_id>/', views.detail, name='detail'),
    path('<int:order_id>/invoice.pdf', views.invoice, name='invoice'),
    # No price in the URL: the amount is computed from the order server-side.
    path('payment/<int:order_id>/', views.payment, name='payment'),
    path('verify/', views.verify, name='verify'),
    path('sslcommerz/return/', views.sslcommerz_return, name='sslcommerz_return'),
    path('sslcommerz/ipn/', views.sslcommerz_ipn, name='sslcommerz_ipn'),
    path('apply-coupon/<int:order_id>/', views.coupon_apply, name='coupon_apply'),
    path('cancel/<int:order_id>/', views.order_cancel, name='cancel'),
    path('gateway/<str:token>/', views.fake_gateway, name='fake_gateway'),
]
