from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from accounts import account_views, views
from accounts.forms import StyledPasswordResetForm, StyledSetPasswordForm

app_name = "accounts"

urlpatterns = [
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('register/', views.register, name='register'),

    # Forgotten password: Django's own views, with this shop's templates.
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='accounts/reset/request.html',
        email_template_name='accounts/reset/email.txt',
        subject_template_name='accounts/reset/subject.txt',
        form_class=StyledPasswordResetForm,
        success_url=reverse_lazy('accounts:password_reset_done'),
    ), name='password_reset'),
    path('password-reset/sent/', auth_views.PasswordResetDoneView.as_view(
        template_name='accounts/reset/sent.html',
    ), name='password_reset_done'),
    path('password-reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='accounts/reset/confirm.html',
        form_class=StyledSetPasswordForm,
        success_url=reverse_lazy('accounts:password_reset_complete'),
    ), name='password_reset_confirm'),
    path('password-reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='accounts/reset/complete.html',
    ), name='password_reset_complete'),

    # The customer's own account section.
    path('', account_views.overview, name='overview'),
    path('orders/', account_views.orders, name='orders'),
    path('profile/', account_views.profile, name='profile'),
    path('password/', account_views.password_change, name='password_change'),

    path('addresses/', account_views.addresses, name='addresses'),
    path('addresses/add/', account_views.address_add, name='address_add'),
    path('addresses/<int:pk>/edit/', account_views.address_edit, name='address_edit'),
    path('addresses/<int:pk>/delete/', account_views.address_delete, name='address_delete'),
    path('addresses/<int:pk>/default/', account_views.address_default, name='address_default'),

    path('payment-methods/', account_views.payment_methods, name='payment_methods'),
    path('payment-methods/add/', account_views.payment_method_add, name='payment_method_add'),
    path('payment-methods/<int:pk>/edit/', account_views.payment_method_edit, name='payment_method_edit'),
    path('payment-methods/<int:pk>/delete/', account_views.payment_method_delete, name='payment_method_delete'),
    path('payment-methods/<int:pk>/default/', account_views.payment_method_default,
         name='payment_method_default'),

    path('wishlist/', account_views.wishlist, name='wishlist'),
    path('wishlist/add/<int:product_id>/', account_views.wishlist_add, name='wishlist_add'),
    path('wishlist/remove/<int:product_id>/', account_views.wishlist_remove, name='wishlist_remove'),

    path('reviews/', account_views.reviews, name='reviews'),
    path('reviews/<int:pk>/edit/', account_views.review_edit, name='review_edit'),
    path('reviews/<int:pk>/delete/', account_views.review_delete, name='review_delete'),
]
