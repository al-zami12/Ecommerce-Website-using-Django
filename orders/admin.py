from functools import partial

from django.contrib import admin, messages
from django.db import transaction

from orders.emails import send_order_shipped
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
    list_display = ('id', 'user', 'created', 'status', 'paid_at', 'discount')
    list_filter = ('status', 'created')
    search_fields = ('id', 'user__email')
    list_select_related = ('user',)
    raw_id_fields = ('coupon',)
    readonly_fields = ('paid_at',)
    fieldsets = (
        (None, {'fields': ('user', 'status', 'paid_at', 'coupon', 'discount')}),
        ('Delivery address', {'fields': Order.SHIPPING_FIELDS}),
    )
    inlines = (OrderItemInline, PaymentInline)
    actions = ('mark_shipped', 'mark_delivered')

    def _advance(self, request, queryset, from_status, to_status):
        # Only orders in the right state move on: a pending (unpaid) order can
        # never be marked shipped by a stray tick in the list.
        ids = list(queryset.filter(status=from_status).values_list('pk', flat=True))
        moved = Order.objects.filter(pk__in=ids, status=from_status).update(status=to_status)
        if to_status == Order.Status.SHIPPED:
            for order in Order.objects.filter(pk__in=ids).select_related('user'):
                transaction.on_commit(partial(send_order_shipped, order))
        skipped = queryset.count() - moved
        label = Order.Status(to_status).label.lower()
        self.message_user(request, f'{moved} order(s) marked {label}.')
        if skipped:
            self.message_user(request, f'{skipped} order(s) skipped: they were not '
                                       f'{Order.Status(from_status).label.lower()}.', messages.WARNING)

    @admin.action(description='Mark selected paid orders as shipped')
    def mark_shipped(self, request, queryset):
        self._advance(request, queryset, Order.Status.PAID, Order.Status.SHIPPED)

    @admin.action(description='Mark selected shipped orders as delivered')
    def mark_delivered(self, request, queryset):
        self._advance(request, queryset, Order.Status.SHIPPED, Order.Status.DELIVERED)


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
