from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from cart.forms import Add2CartForm
from cart.utils.cart import Cart
from shop.models import Product


def detail(request):
    cart = Cart(request)
    # Iterate once up front: that prunes hidden or deleted products, so the
    # template's emptiness check and total see only what can be bought.
    lines = list(cart)
    return render(request, template_name='cart/detail.html', context={'cart': cart, 'lines': lines})


@require_POST
def cart_add(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product.objects.available(), id=product_id)
    form = Add2CartForm(request.POST)

    if form.is_valid():
        cart.add(product=product, quantity=form.cleaned_data['quantity'])
        messages.success(request, f'{product.name} added to your cart.', 'success')
    else:
        messages.error(request, 'Please choose a quantity between 1 and 9.', 'danger')
        return redirect(product.get_absolute_url())

    return redirect('cart:detail')


@require_POST
def cart_update(request, product_id):
    """Set a line's quantity outright, rather than adding to it."""
    cart = Cart(request)
    product = get_object_or_404(Product.objects.available(), id=product_id)
    form = Add2CartForm(request.POST)
    if form.is_valid():
        cart.add(product=product, quantity=form.cleaned_data['quantity'], override=True)
        messages.success(request, f'{product.name}: quantity updated.', 'success')
    else:
        messages.error(request, 'Please choose a quantity between 1 and 9.', 'danger')
    return redirect('cart:detail')


@require_POST
def cart_remove(request, product_id):
    """Removal is a POST because it changes state and needs CSRF protection."""
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)
    cart.remove(product)
    messages.success(request, f'{product.name} removed from your cart.', 'success')
    return redirect('cart:detail')
