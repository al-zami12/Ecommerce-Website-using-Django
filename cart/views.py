from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from cart.forms import Add2CartForm
from cart.utils.cart import Cart, line_key
from orders.services import expire_unpaid_orders
from shop.models import Product


def detail(request):
    cart = Cart(request)
    # Iterate once up front: that prunes hidden or deleted products, so the
    # template's emptiness check and total see only what can be bought.
    lines = list(cart)
    return render(request, template_name='cart/detail.html', context={'cart': cart, 'lines': lines})


def _set_quantity(request, cart, product, wanted, options=None):
    """Put `wanted` units on this line, or as many as are in stock. False if there are none.

    Stock is per product, so other lines of the same product (other sizes, say)
    count against it. This is a courtesy check: stock can still run out before
    checkout, which is why placing the order reserves the units again under a
    database guard.
    """
    others = cart.units_of(product, excluding_key=line_key(product, options))
    # Short? Units held by orders nobody paid for in time may be free again.
    if product.stock - others < wanted and expire_unpaid_orders(product=product):
        product.refresh_from_db(fields=['stock'])
    available = product.stock - others
    if available <= 0:
        messages.error(request, _('Sorry, %(name)s is out of stock.') % {'name': product.name}, 'danger')
        return False
    quantity = min(wanted, available)
    if quantity < wanted:
        messages.warning(request, _('Only %(stock)d %(name)s left, so your cart holds %(quantity)d.') % {
            'stock': product.stock, 'name': product.name, 'quantity': quantity}, 'warning')
    cart.add(product=product, quantity=quantity, override=True, options=options)
    return True


@require_POST
def cart_add(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product.objects.available(), id=product_id)
    form = Add2CartForm(request.POST, product=product)

    if form.is_valid():
        options = form.chosen_options()
        wanted = cart.quantity_of(product, options) + form.cleaned_data['quantity']
        if not _set_quantity(request, cart, product, wanted, options):
            return redirect(product.get_absolute_url())
        messages.success(request, _('%(name)s added to your cart.') % {'name': product.name}, 'success')
    else:
        if set(form.errors) - {'quantity'}:
            missing = ', '.join(form.fields[kind].label.lower() for kind in form.option_kinds if kind in form.errors)
            messages.error(request, _('Please choose a %(options)s.') % {'options': missing}, 'danger')
        else:
            messages.error(request, _('Please choose a quantity between 1 and 9.'), 'danger')
        return redirect(product.get_absolute_url())

    return redirect('cart:detail')


@require_POST
def cart_update(request, product_id):
    """Set a line's quantity outright, rather than adding to it.

    `line` (posted by the cart page) names which line of the product, when it
    has options; without it, the product's option-less line.
    """
    cart = Cart(request)
    product = get_object_or_404(Product.objects.available(), id=product_id)
    options = cart.options_of(request.POST.get('line', ''))
    form = Add2CartForm(request.POST)
    if form.is_valid():
        if _set_quantity(request, cart, product, form.cleaned_data['quantity'], options):
            messages.success(request, _('%(name)s: quantity updated.') % {'name': product.name}, 'success')
    else:
        messages.error(request, _('Please choose a quantity between 1 and 9.'), 'danger')
    return redirect('cart:detail')


@require_POST
def cart_remove(request, product_id):
    """Removal is a POST because it changes state and needs CSRF protection."""
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)
    cart.remove(product, key=request.POST.get('line') or None)
    messages.success(request, _('%(name)s removed from your cart.') % {'name': product.name}, 'success')
    return redirect('cart:detail')
