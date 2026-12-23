from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group

# The local UserCreationForm is required here: Django's built-in one is a
# ModelForm over a `username` field, which this user model does not have.
from accounts.forms import AdminLoginForm, UserChangeForm, UserCreationForm
from accounts.models import Address, PaymentMethod, User, WishlistItem


class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    list_display = ('full_name', 'phone_number', 'email', 'is_admin')
    list_filter = ('is_admin',)
    fieldsets = (
        ('Main', {'fields': ('full_name', 'email', 'phone_number', 'password')}),
        ('Personal info', {'fields': ('email_confirmed', 'is_active')}),
        ('Permissions', {'fields': ('is_admin',)}),
    )
    add_fieldsets = (
        (None, {
            'fields': ('full_name', 'phone_number', 'email', 'password1', 'password2')
        }),
    )
    search_fields = ('email',)
    ordering = ('email',)
    filter_horizontal = ()


admin.site.login_form = AdminLoginForm
admin.site.register(User, UserAdmin)
admin.site.unregister(Group)


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ('user', 'label', 'city', 'country', 'is_default')
    list_filter = ('is_default', 'country')
    search_fields = ('user__email', 'label', 'city', 'line1')
    raw_id_fields = ('user',)


@admin.register(PaymentMethod)
class PaymentMethodAdmin(admin.ModelAdmin):
    list_display = ('user', '__str__', 'nickname', 'exp_month', 'exp_year', 'is_default')
    list_filter = ('kind', 'is_default')
    search_fields = ('user__email', 'nickname')
    raw_id_fields = ('user',)


@admin.register(WishlistItem)
class WishlistItemAdmin(admin.ModelAdmin):
    list_display = ('user', 'product', 'added')
    search_fields = ('user__email', 'product__name')
    raw_id_fields = ('user', 'product')
