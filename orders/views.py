import logging
from datetime import timedelta

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from accounts.decorators import confirmed_email_required
from accounts.limits import Limit
from accounts.models import Address
from cart.utils.cart import Cart
from orders.dashboard import sales_summary
from orders.forms import CheckoutForm, CouponForm
from orders.gateways import FakeGateway, GatewayError, get_gateway
from orders.invoices import render_invoice
from orders.models import Coupon, Order, OrderItem, Payment
from orders.services import (
    MAX_UNPAID_ORDERS,
    Outcome,
    OutOfStock,
    TooManyUnpaidOrders,
    check_unpaid_orders,
    confirm_free_order,
    confirm_payment,
    expire_unpaid_orders,
    release_stock,
    reserve_stock,
)
from shop.models import Product

logger = logging.getLogger(__name__)

WRONG_COUPONS = Limit('coupon', 10, timedelta(hours=1))
PAYMENTS_STARTED = Limit('payment-start', 20, timedelta(hours=1))


def _checkout_initial(request):
    """Prefill from ?address=<id> (one of the user's own) or their default address."""
    addresses = request.user.addresses.all()
    chosen = None
    if request.GET.get('address', '').isdigit():
        chosen = addresses.filter(pk=request.GET['address']).first()
    chosen = chosen or addresses.filter(is_default=True).first()
    if chosen:
        return CheckoutForm.initial_from(chosen), chosen
    return {'ship_name': request.user.full_name, 'ship_phone': request.user.phone_number}, None


def _render_checkout(request, form, lines, cart, chosen=None):
    return render(request, 'orders/checkout.html', {
        'form': form, 'lines': lines, 'cart': cart, 'chosen': chosen,
        'addresses': request.user.addresses.all(),
    })


@login_required
@confirmed_email_required
def checkout(request):
    """Step between the cart and the order: where should it be delivered?"""
    cart = Cart(request)
    lines = list(cart)
    if not lines:
        messages.error(request, 'Your cart is empty.', 'danger')
        return redirect('cart:detail')
    initial, chosen = _checkout_initial(request)
    return _render_checkout(request, CheckoutForm(initial=initial), lines, cart, chosen)


@login_required
@confirmed_email_required
@require_POST
def order_create(request):
    """Turn the session cart and the checkout form into an order.

    Prices are read from the Product rows, not from the session: the session is
    signed but it is still a client-held copy, and it can be stale if a price
    changed while the item sat in the cart.
    """
    cart = Cart(request)
    # Iterating prunes products that were hidden or deleted since they were
    # added, so check emptiness on what is left rather than on len(cart).
    lines = list(cart)
    if not lines:
        messages.error(request, 'Your cart is empty.', 'danger')
        return redirect('cart:detail')

    form = CheckoutForm(request.POST)
    if not form.is_valid():
        return _render_checkout(request, form, lines, cart)
    address = {name: form.cleaned_data[name] for name in Order.SHIPPING_FIELDS}

    expire_unpaid_orders()
    try:
        with transaction.atomic():
            check_unpaid_orders(request.user)
            order = Order.objects.create(user=request.user, **address)
            OrderItem.objects.bulk_create([
                OrderItem(
                    order=order,
                    product=item['product'],
                    product_name=item['product'].name,
                    options=item['options_label'],
                    price=item['product'].price,
                    quantity=item['quantity'],
                )
                for item in lines
            ])
            reserve_stock(order)
            if form.cleaned_data['save_address']:
                _save_address(request.user, address)
    except TooManyUnpaidOrders:
        messages.error(request, f'You already have {MAX_UNPAID_ORDERS} unpaid orders. Please pay for one or cancel it, '
                                'then try again. Your cart is still here.', 'danger')
        return redirect('accounts:orders')
    except OutOfStock as shortage:
        # The atomic block rolled the whole order back; the cart is untouched.
        product = Product.objects.get(pk=shortage.product.pk)
        left = f'only {product.stock} left' if product.stock else 'it has just sold out'
        messages.error(request, f'Sorry, not enough {product.name} in stock: {left}. '
                                'Please adjust your cart.', 'danger')
        return redirect('cart:detail')

    # Only after the order is safely committed, so a rollback cannot lose the cart.
    cart.clear()
    return redirect('orders:detail', order.id)


def _save_address(user, address):
    fields = dict(recipient_name=address['ship_name'], phone_number=address['ship_phone'],
                  line1=address['ship_line1'], line2=address['ship_line2'], city=address['ship_city'],
                  postal_code=address['ship_postal_code'], country=address['ship_country'])
    if not user.addresses.filter(**fields).exists():
        Address.objects.create(user=user, label=address['ship_city'] or 'Delivery', **fields)


@login_required
def detail(request, order_id):
    order = get_object_or_404(
        Order.objects.prefetch_related('items__product'),
        id=order_id,
        user=request.user,
    )
    return render(request, 'orders/order.html', {'order': order, 'form': CouponForm()})


@staff_member_required
def dashboard(request):
    """Sales for the last 30 days, what is waiting to ship, and what is running out."""
    return render(request, 'orders/dashboard.html', sales_summary())


@login_required
def invoice(request, order_id):
    """The paid order as a PDF. Its owner, or staff, may download it."""
    orders = Order.objects.select_related('user').prefetch_related('items')
    if not request.user.is_staff:
        orders = orders.filter(user=request.user)
    order = get_object_or_404(orders, id=order_id)
    if not order.is_paid:
        raise Http404('Unpaid orders have no invoice yet.')
    response = HttpResponse(render_invoice(order), content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="invoice-{order.id}.pdf"'
    return response


@login_required
@require_POST
def payment(request, order_id):
    """Hand off to the gateway.

    The amount is computed here from the order. Nothing the client sends
    influences what is charged.
    """
    order = get_object_or_404(Order, id=order_id, user=request.user)

    if order.is_paid:
        messages.info(request, 'This order has already been paid.', 'info')
        return redirect('orders:detail', order.id)
    if order.status == Order.Status.CANCELLED:
        messages.error(request, 'This order was cancelled.', 'danger')
        return redirect('orders:detail', order.id)
    if order.get_total_price <= 0:
        # A gateway cannot charge zero (a 100% coupon, say), so a free order is
        # confirmed here, under the same row lock verify() takes.
        confirm_free_order(order)
        messages.success(request, 'Nothing to pay: your order is confirmed.', 'success')
        return redirect('orders:detail', order.id)

    if not PAYMENTS_STARTED.hit(request.user.pk):
        messages.error(request, 'You have started many payments. Please try again in an hour.', 'danger')
        return redirect('orders:detail', order.id)

    callback_url = request.build_absolute_uri(reverse('orders:verify'))
    try:
        return redirect(get_gateway().start(order, callback_url))
    except GatewayError as exc:
        messages.error(request, f'Payment could not be started: {exc}', 'danger')
        return redirect('orders:detail', order.id)


@csrf_exempt
@require_http_methods(['GET', 'POST'])
def sslcommerz_return(request):
    """Where SSLCOMMERZ sends the customer back after paying, failing or cancelling.

    It arrives as a cross-site POST, so it carries no CSRF token and the browser
    withholds the session cookie. This view therefore decides nothing: it
    forwards the two ids to `verify` as a normal GET, where the customer is
    logged in again and every check runs.
    """
    data = request.POST if request.method == 'POST' else request.GET
    params = {key: data[key] for key in ('val_id', 'tran_id') if data.get(key)}
    return redirect(f'{reverse("orders:verify")}?{urlencode(params)}')


@csrf_exempt
@require_POST
def sslcommerz_ipn(request):
    """SSLCOMMERZ's server-to-server payment notification (IPN).

    Arrives without a customer session, so there is no ownership check here:
    it must name a stored Payment, and the val_id is re-validated with
    SSLCOMMERZ's API, which is what makes it safe. Whichever of this and the browser's
    return arrives first marks the order paid; the other changes nothing.
    """
    gateway = get_gateway()
    if not hasattr(gateway, 'validate'):
        raise Http404
    tran_id = request.POST.get('tran_id', '')
    result = gateway.validate(request.POST.get('val_id', ''), tran_id)
    if not result.success:
        # %r, and cut short: this text comes from whoever sent the request.
        logger.warning('IPN not accepted for tran_id %.80r: %s', tran_id, result.message)
        return HttpResponse('IGNORED')
    order, outcome = confirm_payment(result.payment, result.reference)
    logger.info('IPN for order %s: %s.', order.id, outcome.value)
    return HttpResponse('OK')


@login_required
def verify(request):
    result = get_gateway().verify(request)
    if not result.success:
        messages.error(request, result.message or 'Payment failed.', 'danger')
        return redirect('shop:home')

    payment_attempt = result.payment
    if payment_attempt.order.user_id != request.user.id:
        raise Http404

    order, outcome = confirm_payment(payment_attempt, result.reference)
    if outcome == Outcome.ALREADY_PAID:
        # A replayed or double-clicked callback. Not an error.
        messages.info(request, 'This order has already been paid.', 'info')
    elif outcome == Outcome.AMOUNT_MISMATCH:
        messages.error(request, 'The order total changed after payment started. Please try again.', 'danger')
    else:
        messages.success(request, f'Payment successful. Reference: {result.reference}', 'success')
    return redirect('orders:detail', order.id)


@login_required
@require_POST
def order_cancel(request, order_id):
    """A customer may cancel an order until it is paid; after that it is the shop's to refund."""
    with transaction.atomic():
        order = get_object_or_404(Order.objects.select_for_update(), id=order_id, user=request.user)
        if not order.is_pending:
            messages.error(request, 'Only an order that is still awaiting payment can be cancelled.', 'danger')
            return redirect('orders:detail', order.id)
        order.status = Order.Status.CANCELLED
        order.save(update_fields=['status', 'updated'])
        release_stock(order)
    messages.success(request, f'Order #{order.id} was cancelled.', 'success')
    return redirect('orders:detail', order.id)


@login_required
@require_POST
def coupon_apply(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)

    if not order.is_pending:
        messages.error(request, 'This order has already been paid.' if order.is_paid
                       else 'This order was cancelled.', 'danger')
        return redirect('orders:detail', order.id)

    form = CouponForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Please enter a coupon code.', 'danger')
        return redirect('orders:detail', order.id)

    # Counted before looking, and given back if the code is right.
    if not WRONG_COUPONS.hit(request.user.pk):
        logger.warning('Coupon codes limited for user %s.', request.user.pk)
        messages.error(request, 'Too many wrong codes. Please try again in an hour.', 'danger')
        return redirect('orders:detail', order.id)

    now = timezone.now()
    coupon = Coupon.objects.filter(
        code__iexact=form.cleaned_data['code'],
        valid_from__lte=now,
        valid_to__gt=now,
        status=True,
    ).first()

    if coupon is None:
        messages.error(request, 'This coupon does not exist or has expired.', 'danger')
        return redirect('orders:detail', order.id)

    WRONG_COUPONS.give_back(request.user.pk)
    order.coupon = coupon
    order.discount = coupon.discount
    order.save(update_fields=['coupon', 'discount', 'updated'])
    messages.success(request, f'Coupon applied: {coupon.discount}% off.', 'success')
    return redirect('orders:detail', order.id)


# ---------------------------------------------------------------------------
# Development-only stand-in for an external payment page. In production this
# view has no equivalent: the customer would be on the provider's own site.
# ---------------------------------------------------------------------------

@login_required
def fake_gateway(request, token):
    payment_attempt = get_object_or_404(
        Payment.objects.select_related('order'),
        token=token,
        order__user=request.user,
    )

    callback = request.POST.get('callback') or request.GET.get('callback') or ''
    if not url_has_allowed_host_and_scheme(
        url=callback,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        raise Http404

    if request.method == 'POST':
        if 'cancel' in request.POST:
            payment_attempt.status = Payment.Status.FAILED
            payment_attempt.save(update_fields=['status', 'updated'])
            return redirect(f'{callback}?{urlencode({"Status": "NOK"})}')

        signed = FakeGateway.sign(payment_attempt.token)
        return redirect(f'{callback}?{urlencode({"Status": "OK", "token": signed})}')

    return render(request, 'orders/fake_gateway.html', {
        'payment': payment_attempt,
        'callback': callback,
    })
