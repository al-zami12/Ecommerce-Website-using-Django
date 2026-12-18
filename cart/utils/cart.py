from decimal import Decimal

from shop.models import Product

CART_SESSION_ID = 'cart'


class Cart:
    """A shopping cart backed by the session, so anonymous users can shop.

    Prices are stored as strings because the session is serialised to JSON,
    which has no decimal type; storing floats would drift when totalled. The
    stored price is a display snapshot only — `orders.views.order_create` reads
    prices from the Product rows, never from here.
    """

    MAX_QUANTITY = 9

    def __init__(self, request):
        self.session = request.session
        self.cart = self.session.setdefault(CART_SESSION_ID, {})

    def __iter__(self):
        product_ids = list(self.cart.keys())
        products = {str(product.id): product for product in Product.objects.available().filter(id__in=product_ids)}

        # A product deleted or hidden since it was added would otherwise be
        # yielded, and checkout builds the order from this iterator. Drop it
        # from the session instead.
        stale = [product_id for product_id in product_ids if product_id not in products]
        if stale:
            for product_id in stale:
                del self.cart[product_id]
            self.save()

        for product_id, product in products.items():
            item = dict(self.cart[product_id])
            item['product'] = product
            item['price'] = Decimal(item['price'])
            item['total_price'] = item['price'] * item['quantity']
            yield item

    def __len__(self):
        """Total number of units in the cart.

        Also what makes `{% if cart %}` correctly report an empty cart.
        """
        return sum(item['quantity'] for item in self.cart.values())

    def add(self, product, quantity=1, override=False):
        product_id = str(product.id)
        entry = self.cart.setdefault(product_id, {'quantity': 0, 'price': str(product.price)})

        new_quantity = quantity if override else entry['quantity'] + quantity
        # Clamp to the same bound Add2CartForm enforces; without this, repeated
        # adds walk straight past the per-request maximum.
        entry['quantity'] = max(1, min(new_quantity, self.MAX_QUANTITY))
        entry['price'] = str(product.price)

        self.save()

    def quantity_of(self, product):
        return self.cart.get(str(product.id), {}).get('quantity', 0)

    def remove(self, product):
        product_id = str(product.id)
        if product_id in self.cart:
            del self.cart[product_id]
            self.save()

    def save(self):
        self.session.modified = True

    def get_total_price(self):
        return sum(
            (Decimal(item['price']) * item['quantity'] for item in self.cart.values()),
            Decimal('0.00'),
        )

    def clear(self):
        self.session.pop(CART_SESSION_ID, None)
        self.cart = {}
        self.save()
