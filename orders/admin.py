from django.contrib import admin

from orders.models import Coupon, Order, OrderItem, Payment


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    raw_id_fields = ('product',)
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    readonly_fields = ('amount', 'token', 'status', 'reference', 'created', 'updated')
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'created', 'status', 'discount')
    list_filter = ('status', 'created')
    search_fields = ('id', 'user__email')
    list_select_related = ('user',)
    raw_id_fields = ('coupon',)
    inlines = (OrderItemInline, PaymentInline)


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ('code', 'valid_from', 'valid_to', 'discount', 'status')
    list_filter = ('status', 'valid_from', 'valid_to')
    search_fields = ('code',)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('token', 'order', 'amount', 'status', 'created')
    list_filter = ('status', 'created')
    search_fields = ('token', 'reference', 'order__id')
    readonly_fields = ('order', 'amount', 'token', 'status', 'reference', 'created', 'updated')
