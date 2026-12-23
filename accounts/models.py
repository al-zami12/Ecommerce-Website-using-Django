from datetime import date

from django.contrib.auth.models import AbstractBaseUser
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models, transaction

from accounts.fields import LowercaseEmailField
from accounts.managers import MyUserManager


class User(AbstractBaseUser):
    email = LowercaseEmailField(max_length=100, unique=True)
    full_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=100)
    is_admin = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    email_confirmed = models.BooleanField(
        default=False, help_text='They opened a link sent to this address. Needed before a first order.')

    objects = MyUserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name', 'phone_number']

    def __str__(self):
        return self.email

    def has_perm(self, perm, obj=None):
        """Does the user have a specific permission?

        This model has no per-permission storage, so admins get everything and
        everyone else gets nothing.
        """
        return self.is_admin

    def has_module_perms(self, app_label):
        """Does the user have permissions to view the app `app_label`?"""
        return self.is_admin

    @property
    def is_staff(self):
        """Is the user a member of staff?"""
        # Simplest possible answer: All admins are staff
        return self.is_admin


class DefaultPerUser(models.Model):
    """A row a user can own several of, with exactly one marked as default.

    A user's first row becomes the default, marking another row the default
    clears the old one, and deleting the default promotes the newest remaining
    row. The partial unique constraint on each subclass is the backstop that
    makes two defaults impossible even if this logic is bypassed.
    """

    is_default = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if not self._siblings().exists():
                self.is_default = True
            elif self.is_default:
                # Clear first: the constraint would reject a second default.
                self._siblings().filter(is_default=True).update(is_default=False)
            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        with transaction.atomic():
            siblings = self._siblings()
            was_default = self.is_default
            result = super().delete(*args, **kwargs)
            if was_default:
                successor = siblings.order_by('-created', '-pk').first()
                if successor is not None:
                    successor.is_default = True
                    successor.save(update_fields=['is_default'])
            return result

    def _siblings(self):
        return type(self).objects.filter(user_id=self.user_id).exclude(pk=self.pk)

    def make_default(self):
        self.is_default = True
        self.save()


class Address(DefaultPerUser):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='addresses')
    label = models.CharField(max_length=50, help_text='A name for this address, such as Home or Office.')
    recipient_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=20)
    line1 = models.CharField('address line 1', max_length=200)
    line2 = models.CharField('address line 2', max_length=200, blank=True)
    city = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, default='Bangladesh')

    class Meta:
        ordering = ('-is_default', 'label')
        verbose_name_plural = 'addresses'
        constraints = [
            models.UniqueConstraint(
                fields=['user'], condition=models.Q(is_default=True), name='one_default_address_per_user',
            ),
        ]

    def __str__(self):
        return f'{self.label}: {self.line1}, {self.city}'

    def lines(self):
        """The address as printable lines, skipping blanks."""
        city = ' '.join(part for part in (self.city, self.postal_code) if part)
        return [line for line in (self.recipient_name, self.line1, self.line2, city, self.country) if line]


class PaymentMethod(DefaultPerUser):
    """A customer's label for a way they pay, never the credential itself.

    Only the last four digits are kept, enough to tell two cards apart. A full
    card number or CVV is never accepted or stored: the customer always types
    those on the gateway's own page, which keeps the shop out of PCI DSS scope.
    """

    class Kind(models.TextChoices):
        CARD = 'card', 'Card'
        BKASH = 'bkash', 'bKash'
        NAGAD = 'nagad', 'Nagad'
        ROCKET = 'rocket', 'Rocket'

    class Brand(models.TextChoices):
        VISA = 'visa', 'Visa'
        MASTERCARD = 'mastercard', 'Mastercard'
        AMEX = 'amex', 'American Express'
        OTHER = 'other', 'Other card'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='payment_methods')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CARD)
    brand = models.CharField(max_length=12, choices=Brand.choices, blank=True, help_text='Cards only.')
    nickname = models.CharField(max_length=50, blank=True)
    last4 = models.CharField(
        'last 4 digits', max_length=4,
        validators=[RegexValidator(r'^\d{4}$', 'Enter exactly 4 digits.')],
        help_text='Last 4 digits of the card number or wallet phone number. Never enter the full number.',
    )
    exp_month = models.PositiveSmallIntegerField(
        'expiry month', null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    exp_year = models.PositiveSmallIntegerField('expiry year', null=True, blank=True)

    class Meta:
        ordering = ('-is_default', '-created')
        constraints = [
            models.UniqueConstraint(
                fields=['user'], condition=models.Q(is_default=True), name='one_default_payment_method_per_user',
            ),
        ]

    def __str__(self):
        name = self.get_brand_display() if self.kind == self.Kind.CARD and self.brand else self.get_kind_display()
        return f'{name} •••• {self.last4}'

    @property
    def is_card(self):
        return self.kind == self.Kind.CARD

    def is_expired(self, today=None):
        """A card is valid through the last day of its expiry month."""
        if not (self.is_card and self.exp_month and self.exp_year):
            return False
        today = today or date.today()
        return (today.year, today.month) > (self.exp_year, self.exp_month)


class AttemptCount(models.Model):
    """How often something limited was tried. Written and read by accounts.limits."""

    key = models.CharField(max_length=64, primary_key=True, help_text='A hash of what is limited and for whom.')
    count = models.PositiveIntegerField(default=0)
    expires = models.DateTimeField(db_index=True)

    def __str__(self):
        return f'{self.key[:8]}: {self.count} until {self.expires}'


class WishlistItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='wishlist_items')
    product = models.ForeignKey('shop.Product', on_delete=models.CASCADE, related_name='wishlisted_by')
    added = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-added',)
        constraints = [
            models.UniqueConstraint(fields=['user', 'product'], name='one_wishlist_entry_per_product'),
        ]

    def __str__(self):
        return f'{self.user} wants {self.product}'
