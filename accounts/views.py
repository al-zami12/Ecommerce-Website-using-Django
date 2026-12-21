import logging

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts import throttle
from accounts.forms import UserLoginForm, UserRegistrationForm

logger = logging.getLogger(__name__)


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
            if throttle.is_locked(request, data['email']):
                logger.warning('Login locked for %s from %s.', data['email'], request.META.get('REMOTE_ADDR'))
                messages.error(request, 'Too many failed attempts. Please wait 15 minutes, or reset your password.',
                               'danger')
                return render(request, 'accounts/login.html', {'form': form, 'next': request.GET.get('next', '')})
            user = authenticate(request, email=data['email'], password=data['password'])
            if user is None:
                throttle.record_failure(request, data['email'])
            else:
                throttle.reset(request, data['email'])
                login(request, user)
                messages.success(request, f'Welcome back, {user.full_name}.', 'success')
                return redirect(safe_redirect_target(request))
            messages.error(request, 'That email and password do not match an account.', 'danger')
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
            user = form.save()
            login(request, user)
            messages.success(request, 'Welcome! Your account is ready.', 'success')
            return redirect('shop:home')
    else:
        form = UserRegistrationForm()
    return render(request, 'accounts/register.html', {'form': form})
