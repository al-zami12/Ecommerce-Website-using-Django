"""The customer's own account section: everything under /accounts/ past login.

Every lookup here is scoped to request.user, so another customer's id is a 404
rather than their data. Anything that changes state is POST-only.
"""

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts import emails
from accounts.forms import (
    AddressForm,
    EmailChangeForm,
    PaymentMethodForm,
    ProfileForm,
    StyledPasswordChangeForm,
    add_bootstrap_classes,
)
from accounts.models import Address, PaymentMethod, WishlistItem
from accounts.views import (
    CONFIRMATIONS_PER_USER,
    TOO_MANY_CONFIRMATIONS,
    reset_page_url,
    safe_redirect_target,
    send_confirmation,
)
from cart.forms import Add2CartForm
from orders.models import Order, OrderItem
from shop.forms import ReviewForm
from shop.models import Product, Review


def _orders_for(user):
    return Order.objects.filter(user=user).select_related('coupon').prefetch_related(
        Prefetch('items', queryset=OrderItem.objects.select_related('product')),
    )


@login_required
def overview(request):
    user = request.user
    return render(request, 'accounts/account/overview.html', {
        'section': 'overview',
        'recent_orders': _orders_for(user)[:3],
        'default_address': user.addresses.filter(is_default=True).first(),
        'default_payment': user.payment_methods.filter(is_default=True).first(),
        'counts': {
            'orders': user.orders.count(),
            'wishlist': user.wishlist_items.count(),
            'addresses': user.addresses.count(),
            'payment_methods': user.payment_methods.count(),
            'reviews': user.reviews.count(),
        },
    })


@login_required
def orders(request):
    return render(request, 'accounts/account/orders.html', {
        'section': 'orders',
        'orders': _orders_for(request.user),
    })


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your details were saved.', 'success')
        return redirect('accounts:profile')
    return render(request, 'accounts/account/profile.html', {'section': 'profile', 'form': form})


@login_required
def password_change(request):
    form = StyledPasswordChangeForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        # Changing the password invalidates every session's hash; refresh this
        # one so the customer is not logged out by their own change.
        update_session_auth_hash(request, user)
        emails.send_password_changed(user, reset_page_url(request))
        messages.success(request, 'Your password was changed.', 'success')
        return redirect('accounts:profile')
    return render(request, 'accounts/account/password.html', {'section': 'profile', 'form': form})


@login_required
def email_change(request):
    """Ask for a new email address. It takes effect when the link sent to it is used."""
    form = EmailChangeForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        new_email = form.cleaned_data['new_email']
        if not CONFIRMATIONS_PER_USER.hit(request.user.pk):
            messages.error(request, TOO_MANY_CONFIRMATIONS, 'danger')
            return redirect('accounts:profile')
        send_confirmation(request, request.user, new_email)
        emails.send_email_change_notice(request.user, new_email, reset_page_url(request))
        messages.success(request, f'Almost done: open the link we sent to {new_email}. '
                                  'Until then your address stays as it is.', 'success')
        return redirect('accounts:profile')
    return render(request, 'accounts/account/email.html', {'section': 'profile', 'form': form})


@login_required
@require_POST
def email_resend(request):
    """Send the sign-up link again."""
    if request.user.email_confirmed:
        messages.info(request, 'Your email address is already confirmed.', 'info')
    elif not CONFIRMATIONS_PER_USER.hit(request.user.pk):
        messages.error(request, TOO_MANY_CONFIRMATIONS, 'danger')
    else:
        send_confirmation(request, request.user, request.user.email)
        messages.success(request, f'We sent a new link to {request.user.email}.', 'success')
    return redirect('accounts:profile')


# ---------------------------------------------------------------------------
# Addresses and payment methods share one shape: list, add, edit, delete,
# make default. These helpers hold that shape; the views below name the parts.
# ---------------------------------------------------------------------------

def _owned(model, request, pk):
    return get_object_or_404(model, pk=pk, user=request.user)


def _edit_owned(request, *, form_class, instance, list_url, template, section, noun):
    form = form_class(request.POST or None, instance=instance)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.user = request.user
        obj.save()
        verb = 'updated' if instance and instance.pk else 'saved'
        messages.success(request, f'{noun.capitalize()} {verb}.', 'success')
        return redirect(list_url)
    return render(request, template, {
        'section': section, 'form': form, 'object': instance, 'noun': noun, 'list_url': list_url,
    })


def _delete_owned(request, model, pk, list_url, noun):
    _owned(model, request, pk).delete()
    messages.success(request, f'{noun.capitalize()} deleted.', 'success')
    return redirect(list_url)


def _make_default_owned(request, model, pk, list_url, noun):
    obj = _owned(model, request, pk)
    obj.make_default()
    messages.success(request, f'{obj} is now your default {noun}.', 'success')
    return redirect(list_url)


@login_required
def addresses(request):
    return render(request, 'accounts/account/addresses.html', {
        'section': 'addresses',
        'addresses': request.user.addresses.all(),
    })


@login_required
def address_add(request):
    return _edit_owned(request, form_class=AddressForm, instance=None, list_url='accounts:addresses',
                       template='accounts/account/address_form.html', section='addresses', noun='address')


@login_required
def address_edit(request, pk):
    return _edit_owned(request, form_class=AddressForm, instance=_owned(Address, request, pk),
                       list_url='accounts:addresses', template='accounts/account/address_form.html',
                       section='addresses', noun='address')


@login_required
@require_POST
def address_delete(request, pk):
    return _delete_owned(request, Address, pk, 'accounts:addresses', 'address')


@login_required
@require_POST
def address_default(request, pk):
    return _make_default_owned(request, Address, pk, 'accounts:addresses', 'address')


@login_required
def payment_methods(request):
    return render(request, 'accounts/account/payment_methods.html', {
        'section': 'payment_methods',
        'methods': request.user.payment_methods.all(),
    })


@login_required
def payment_method_add(request):
    return _edit_owned(request, form_class=PaymentMethodForm, instance=None, list_url='accounts:payment_methods',
                       template='accounts/account/payment_method_form.html', section='payment_methods',
                       noun='payment method')


@login_required
def payment_method_edit(request, pk):
    return _edit_owned(request, form_class=PaymentMethodForm, instance=_owned(PaymentMethod, request, pk),
                       list_url='accounts:payment_methods', template='accounts/account/payment_method_form.html',
                       section='payment_methods', noun='payment method')


@login_required
@require_POST
def payment_method_delete(request, pk):
    return _delete_owned(request, PaymentMethod, pk, 'accounts:payment_methods', 'payment method')


@login_required
@require_POST
def payment_method_default(request, pk):
    return _make_default_owned(request, PaymentMethod, pk, 'accounts:payment_methods', 'payment method')


# ---------------------------------------------------------------------------
# Wishlist
# ---------------------------------------------------------------------------

@login_required
def wishlist(request):
    return render(request, 'accounts/account/wishlist.html', {
        'section': 'wishlist',
        'items': request.user.wishlist_items.select_related('product'),
        'cart_form': Add2CartForm(initial={'quantity': 1}),
    })


@login_required
@require_POST
def wishlist_add(request, product_id):
    product = get_object_or_404(Product.objects.available(), id=product_id)
    _, created = WishlistItem.objects.get_or_create(user=request.user, product=product)
    if created:
        messages.success(request, f'{product.name} saved to your wishlist.', 'success')
    return redirect(safe_redirect_target(request, default='accounts:wishlist'))


@login_required
@require_POST
def wishlist_remove(request, product_id):
    # Not limited to available products: a hidden product can still be removed.
    deleted, _ = WishlistItem.objects.filter(user=request.user, product_id=product_id).delete()
    if deleted:
        messages.success(request, 'Removed from your wishlist.', 'success')
    return redirect(safe_redirect_target(request, default='accounts:wishlist'))


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------

@login_required
def reviews(request):
    return render(request, 'accounts/account/reviews.html', {
        'section': 'reviews',
        'reviews': request.user.reviews.select_related('product'),
    })


@login_required
def review_edit(request, pk):
    review = _owned(Review, request, pk)
    form = ReviewForm(request.POST or None, instance=review)
    add_bootstrap_classes(form)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Review updated.', 'success')
        return redirect('accounts:reviews')
    return render(request, 'accounts/account/review_form.html', {
        'section': 'reviews', 'form': form, 'review': review,
    })


@login_required
@require_POST
def review_delete(request, pk):
    return _delete_owned(request, Review, pk, 'accounts:reviews', 'review')
