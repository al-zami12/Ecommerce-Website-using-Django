from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect


def confirmed_email_required(view):
    """Send customers who have not confirmed their email address to do that first. Goes under @login_required."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if settings.REQUIRE_CONFIRMED_EMAIL and not request.user.email_confirmed:
            messages.warning(request, 'Before you order, please confirm your email address: open the link we sent '
                                      f'to {request.user.email}. Your cart will be waiting.', 'warning')
            return redirect('accounts:profile')
        return view(request, *args, **kwargs)

    return wrapper
