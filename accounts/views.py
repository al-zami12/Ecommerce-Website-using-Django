import logging
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts import email_confirmation, emails, throttle
from accounts.client_ip import client_ip
from accounts.forms import StyledPasswordResetForm, StyledSetPasswordForm, UserLoginForm, UserRegistrationForm
from accounts.limits import Limit
from cart.utils.cart import CART_SESSION_ID

logger = logging.getLogger(__name__)

HOUR = timedelta(hours=1)
# The limits per address leave room for the many customers who can share one:
# an office, or a mobile network.
SIGN_UPS_PER_ADDRESS = Limit('sign-up', 20, HOUR)
RESETS_PER_EMAIL = Limit('password-reset', 5, HOUR)
RESETS_PER_ADDRESS = Limit('password-reset-address', 20, HOUR)
CONFIRMATIONS_PER_USER = Limit('email-confirmation', 5, HOUR)
TOO_MANY_CONFIRMATIONS = 'We have sent you several links already. Please try again in an hour.'


def safe_redirect_target(request, default='shop:home'):
    """Return the validated ?next= target, or the `default` URL name.

    Validating the host is what stops `?next=https://evil.example` from turning
    the login page into an open redirect.
    """
    target = request.POST.get('next') or request.GET.get('next')
    if target and url_has_allowed_host_and_scheme(
        url=target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return target
    return reverse(default)


def user_login(request):
    if request.user.is_authenticated:
        return redirect(safe_redirect_target(request))

    if request.method == 'POST':
        form = UserLoginForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            user = authenticate(request, email=data['email'], password=data['password'])
            if user is not None:
                login(request, user)
                messages.success(request, f'Welcome back, {user.full_name}.', 'success')
                return redirect(safe_redirect_target(request))
            messages.error(request, throttle.LOCKED_MESSAGE if throttle.is_locked(request, data['email'])
                           else 'That email and password do not match an account.', 'danger')
    else:
        form = UserLoginForm()
    return render(request, 'accounts/login.html', {
        'form': form,
        'next': request.GET.get('next', ''),
    })


@require_POST
def user_logout(request):
    logout(request)
    messages.success(request, 'You have been logged out.', 'success')
    return redirect('shop:home')


def register(request):
    if request.user.is_authenticated:
        return redirect('shop:home')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            if SIGN_UPS_PER_ADDRESS.hit(client_ip(request)):
                user = form.save()
                login(request, user)
                send_confirmation(request, user, user.email)
                messages.success(request, 'Welcome! Your account is ready. We sent a link to '
                                          f'{user.email}: open it before your first order.', 'success')
                return redirect('shop:home')
            logger.warning('Sign-ups limited for %s.', client_ip(request))
            messages.error(request, 'Too many new accounts were made from your network. Please try again in an hour.',
                           'danger')
    else:
        form = UserRegistrationForm()
    return render(request, 'accounts/register.html', {'form': form})


class PasswordResetView(auth_views.PasswordResetView):
    """Email a link for choosing a new password, a limited number of times.

    Over the limit nothing is sent, but the page that follows is the same one:
    an error would tell a stranger something about the account.
    """

    template_name = 'accounts/reset/request.html'
    email_template_name = 'accounts/reset/email.txt'
    subject_template_name = 'accounts/reset/subject.txt'
    form_class = StyledPasswordResetForm
    success_url = reverse_lazy('accounts:password_reset_done')

    def form_valid(self, form):
        ip = client_ip(self.request)
        if RESETS_PER_ADDRESS.hit(ip) and RESETS_PER_EMAIL.hit(form.cleaned_data['email'].lower()):
            return super().form_valid(form)
        logger.warning('Password reset emails limited for %s.', ip)
        return redirect(self.get_success_url())


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = 'accounts/reset/confirm.html'
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy('accounts:password_reset_complete')

    def form_valid(self, form):
        response = super().form_valid(form)
        # They read the link at this address, which is what confirming it means.
        form.user.email_confirmed = True
        form.user.save(update_fields=['email_confirmed'])
        emails.send_password_changed(form.user, reset_page_url(self.request))
        return response


def reset_page_url(request):
    """The full address of "Forgot your password?", for emails."""
    return request.build_absolute_uri(reverse('accounts:password_reset'))


def send_confirmation(request, user, email):
    """Email a link that, once used, makes `email` the user's address."""
    url = reverse('accounts:email_confirm', args=[email_confirmation.make_token(user, email)])
    emails.send_email_confirmation(email, request.build_absolute_uri(url))


def email_confirm(request, token):
    """Where that link leads. Works without logging in: it may be opened on another device.

    Opening the page changes nothing, because mail scanners open every link in a
    message. The address is confirmed by the button on it.
    """
    email = email_confirmation.address_in(token)
    if request.method == 'POST' and email:
        user = email_confirmation.confirm(token)
        if user is not None:
            logger.info('Account %s confirmed its email address.', user.pk)
            messages.success(request, f'Thank you. {user.email} is confirmed.', 'success')
            return redirect('cart:detail' if request.session.get(CART_SESSION_ID) else 'accounts:profile')
        email = None
    return render(request, 'accounts/email_confirm.html', {'email': email})
