from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from shop.models import Product

TWO_PLACES = Decimal('0.01')


class Coupon(models.Model):
    code = models.CharField(max_length=30, unique=True)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    discount = models.IntegerField(
        help_text='Percentage off, 0-100.',
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    status = models.BooleanField(default=False)

    def __str__(self):
        return self.code

    def is_valid(self, at=None):
        at = at or timezone.now()
        return self.status and self.valid_from <= at < self.valid_to


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Awaiting payment'
        PAID = 'paid', 'Paid'
        SHIPPED = 'shipped', 'Shipped'
        DELIVERED = 'delivered', 'Delivered'
        CANCELLED = 'cancelled', 'Cancelled'

    # Every status from PAID on means the money has been received.
    PAID_STATUSES = (Status.PAID, Status.SHIPPED, Status.DELIVERED)

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='orders')
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    # The delivery address, copied from the checkout form. Copied, not linked to
    # accounts.Address: editing a saved address later must not change where a
    # past order was sent. Blank only on orders placed before checkout asked.
    ship_name = models.CharField('recipient name', max_length=100, blank=True)
    ship_phone = models.CharField('phone number', max_length=20, blank=True)
    ship_line1 = models.CharField('address line 1', max_length=200, blank=True)
    ship_line2 = models.CharField('address line 2', max_length=200, blank=True)
    ship_city = models.CharField('city', max_length=100, blank=True)
    ship_postal_code = models.CharField('postal code', max_length=20, blank=True)
    ship_country = models.CharField('country', max_length=100, blank=True)
    coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, related_name='orders', null=True, blank=True)
    discount = models.IntegerField(blank=True, null=True, default=None)

    class Meta:
        ordering = ('-created',)

    def __str__(self):
        return f"{self.user} - {self.id}"

    SHIPPING_FIELDS = ('ship_name', 'ship_phone', 'ship_line1', 'ship_line2', 'ship_city',
                       'ship_postal_code', 'ship_country')

    def shipping_lines(self):
        """The delivery address as printable lines, skipping blanks."""
        city = ' '.join(part for part in (self.ship_city, self.ship_postal_code) if part)
        lines = (self.ship_name, self.ship_line1, self.ship_line2, city, self.ship_country)
        return [line for line in lines if line]

    @property
    def is_paid(self):
        return self.status in self.PAID_STATUSES

    @property
    def is_pending(self):
        return self.status == self.Status.PENDING

    @property
    def pay_by(self):
        """When an unpaid order gives its stock back: see orders.services.expire_unpaid_orders."""
        return self.created + timedelta(hours=settings.UNPAID_ORDER_HOURS)

    def mark_paid(self):
        """Record payment. Callers hold a select_for_update lock on this row."""
        self.status = self.Status.PAID
        self.paid_at = timezone.now()
        self.save(update_fields=['status', 'paid_at', 'updated'])

    @property
    def get_subtotal(self):
        return sum((item.get_cost() for item in self.items.all()), Decimal('0.00'))

    def get_discount(self):
        """Absolute amount taken off, derived from the percentage snapshot.

        `discount` is stored on the order rather than read through `coupon` so
        that editing or deleting a coupon later cannot retroactively change what
        a customer was charged.
        """
        if not self.discount:
            return Decimal('0.00')
        return (self.get_subtotal * Decimal(self.discount) / Decimal(100)).quantize(TWO_PLACES, ROUND_HALF_UP)

    @property
    def get_total_price(self):
        return self.get_subtotal - self.get_discount()


class OrderItem(models.Model):
    """One line of an order.

    An order is a financial record, so its lines must not change after the fact.
    `price` and `product_name` are copied from the product when the line is
    created, and the product itself is PROTECTed: a product that has been
    ordered cannot be deleted, only hidden by unticking its status.
    """

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='order_items')
    product_name = models.CharField(max_length=200, help_text='The product name when it was ordered.')
    options = models.CharField(max_length=200, blank=True, help_text='Size, colour and so on, as chosen.')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveSmallIntegerField(default=1)

    def __str__(self):
        return f'{self.quantity} x {self.product_name}'

    def save(self, *args, **kwargs):
        if not self.product_name:
            self.product_name = self.product.name
        super().save(*args, **kwargs)

    @property
    def description(self):
        """"T-shirt (Size: M)" - the name plus the options, for order pages and emails."""
        return f'{self.product_name} ({self.options})' if self.options else self.product_name

    def get_cost(self):
        return self.price * self.quantity


class Payment(models.Model):
    """One attempt to pay an order through a gateway.

    `amount` is snapshotted when the attempt starts, so the amount confirmed at
    the end can be compared against the amount that was actually authorised.
    """

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PAID = 'paid', 'Paid'
        FAILED = 'failed', 'Failed'

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    token = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reference = models.CharField(max_length=100, blank=True, help_text='Identifier returned by the gateway.')
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-created',)

    def __str__(self):
        return f'Payment {self.token} for order {self.order_id} ({self.status})'
