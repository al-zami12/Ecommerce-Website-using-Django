from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


class Category(models.Model):
    sub_category = models.ForeignKey(
        'self', on_delete=models.CASCADE, related_name='sub_categories', null=True, blank=True,
    )
    is_sub = models.BooleanField(default=False)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)

    class Meta:
        ordering = ('name',)
        verbose_name = 'category'
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('shop:category_filter', args=[self.slug])


class ProductQuerySet(models.QuerySet):
    def available(self):
        """Products a customer is allowed to see and buy."""
        return self.filter(status=True)

    def with_average_rating(self):
        """Annotate `avg_rating` so listing pages do not query per product."""
        return self.annotate(avg_rating=Avg('reviews__rating'))


class Product(models.Model):
    category = models.ManyToManyField(Category, related_name='products')
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    image = models.ImageField(upload_to='products/%Y/%b/%d/')
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    status = models.BooleanField(default=True)
    stock = models.PositiveIntegerField(default=0, help_text='Units on hand. Placing an order takes them off.')
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('shop:product_detail', args=[self.slug])

    LOW_STOCK = 5

    @property
    def in_stock(self):
        return self.stock > 0

    @property
    def low_stock(self):
        return 0 < self.stock <= self.LOW_STOCK

    def option_choices(self):
        """(kind, label) pairs for the kinds of option this product offers, in a fixed order."""
        kinds = {option.kind for option in self.options.all()}
        return [(kind, label) for kind, label in ProductOption.Kind.choices if kind in kinds]

    def option_values(self, kind):
        return [option.value for option in self.options.all() if option.kind == kind]

    def offers(self, options):
        """True if `options` picks exactly one current value for each kind this product has."""
        kinds = {kind for kind, _ in self.option_choices()}
        return set(options) == kinds and all(value in self.option_values(kind) for kind, value in options.items())

    def average_rating(self):
        # `avg_rating` comes from with_average_rating(). Fall back to a direct
        # aggregate for instances loaded without it, and cache the result so a
        # template that reads this twice does not query twice.
        if not hasattr(self, 'avg_rating'):
            self.avg_rating = self.reviews.aggregate(avg=Avg('rating'))['avg']
        return round(self.avg_rating or 0, 1)


class ProductOption(models.Model):
    """A size or colour a customer chooses when adding the product to the cart.

    Stock is still counted per product, not per option.
    """

    class Kind(models.TextChoices):
        SIZE = 'size', _('Size')
        COLOUR = 'colour', _('Colour')

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='options')
    kind = models.CharField(max_length=10, choices=Kind.choices)
    value = models.CharField(max_length=50, help_text='For example M, XL, Red or Navy blue.')
    position = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers come first.')

    class Meta:
        ordering = ('kind', 'position', 'id')
        constraints = [
            models.UniqueConstraint(fields=('product', 'kind', 'value'), name='unique_product_option'),
        ]

    def __str__(self):
        return f'{self.get_kind_display()}: {self.value}'


class ProductImage(models.Model):
    """Extra photos for a product's gallery. `Product.image` stays the main one."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='products/gallery/%Y/%m/')
    alt_text = models.CharField(max_length=200, blank=True, help_text='Describes the photo for screen readers.')
    position = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers come first.')

    class Meta:
        ordering = ('position', 'id')

    def __str__(self):
        return f'{self.product.name} photo {self.position}'


class Review(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    rating = models.IntegerField(
        choices=[(i, str(i)) for i in range(1, 6)],
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['product', 'user'], name='one_review_per_user_per_product'),
        ]

    def __str__(self):
        return f"Review by {self.user} on {self.product.name}"
