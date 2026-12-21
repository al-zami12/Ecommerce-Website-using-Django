from decimal import Decimal

from shop.models import Product

CART_SESSION_ID = 'cart'


def line_key(product, options=None):
    """The session key for one cart line.

    A product without options keeps its bare id as the key ("12"), so carts
    saved before options existed still read correctly. With options, each
    choice is part of the key ("12|colour=Red|size=M"), so the same shirt in
    two sizes is two lines.
    """
    parts = [str(product.id if hasattr(product, 'id') else product)]
    parts += [f'{kind}={value}' for kind, value in sorted((options or {}).items())]
    return '|'.join(parts)


def options_label(options):
    """"Colour: Red, Size: M" for display and for the order line."""
    return ', '.join(f'{kind.capitalize()}: {value}' for kind, value in sorted((options or {}).items()))


def _product_id(key):
    return key.split('|', 1)[0]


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
        product_ids = {_product_id(key) for key in self.cart}
        products = {
            str(product.id): product
            for product in Product.objects.available().filter(id__in=product_ids).prefetch_related('options')
        }

        # A product deleted or hidden since it was added, or an option the shop
        # has since removed, would otherwise be yielded, and checkout builds the
        # order from this iterator. Drop such lines from the session instead.
        stale = [key for key, entry in self.cart.items()
                 if _product_id(key) not in products
                 or not products[_product_id(key)].offers(entry.get('options', {}))]
        if stale:
            for key in stale:
                del self.cart[key]
            self.save()

        for key, entry in self.cart.items():
            item = dict(entry)
            item['key'] = key
            item['product'] = products[_product_id(key)]
            item['options'] = entry.get('options', {})
            item['options_label'] = options_label(item['options'])
            item['price'] = Decimal(item['price'])
            item['total_price'] = item['price'] * item['quantity']
            yield item

    def __len__(self):
        """Total number of units in the cart.

        Also what makes `{% if cart %}` correctly report an empty cart.
        """
        return sum(item['quantity'] for item in self.cart.values())

    def add(self, product, quantity=1, override=False, options=None):
        entry = self.cart.setdefault(line_key(product, options), {'quantity': 0, 'price': str(product.price)})
        if options:
            entry['options'] = dict(options)

        new_quantity = quantity if override else entry['quantity'] + quantity
        # Clamp to the same bound Add2CartForm enforces; without this, repeated
        # adds walk straight past the per-request maximum.
        entry['quantity'] = max(1, min(new_quantity, self.MAX_QUANTITY))
        entry['price'] = str(product.price)

        self.save()

    def quantity_of(self, product, options=None):
        return self.cart.get(line_key(product, options), {}).get('quantity', 0)

    def units_of(self, product, excluding_key=None):
        """Units of `product` across all its lines (stock is counted per product, not per option)."""
        pid = str(product.id)
        return sum(entry['quantity'] for key, entry in self.cart.items()
                   if _product_id(key) == pid and key != excluding_key)

    def options_of(self, key):
        return self.cart.get(key, {}).get('options', {})

    def remove(self, product, key=None):
        key = key or line_key(product)
        if key in self.cart and _product_id(key) == str(product.id):
            del self.cart[key]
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
