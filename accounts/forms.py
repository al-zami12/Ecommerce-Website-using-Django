from datetime import date, timedelta

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import (
    PasswordChangeForm,
    PasswordResetForm,
    ReadOnlyPasswordHashField,
    SetPasswordForm,
)
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from accounts import throttle
from accounts.limits import Limit
from accounts.models import Address, PaymentMethod, User

CURRENT_PASSWORD = Limit('current-password', 5, timedelta(minutes=15))


class UserCreationForm(forms.ModelForm):
    """Create a user with a confirmed, validated password.

    Used by the admin's "add user" page. `UserRegistrationForm` subclasses it so
    the public signup and the admin enforce exactly the same password rules.
    """

    password1 = forms.CharField(label='Password', widget=forms.PasswordInput)
    password2 = forms.CharField(label='Confirm password', widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ('email', 'full_name', 'phone_number')

    def clean_password2(self):
        cd = self.cleaned_data
        password1, password2 = cd.get('password1'), cd.get('password2')
        if password1 and password2 and password1 != password2:
            raise ValidationError('The two passwords do not match.')
        return password2

    def _post_clean(self):
        super()._post_clean()
        # Run the AUTH_PASSWORD_VALIDATORS. Done here rather than in
        # clean_password1 so the validators can see the rest of the instance
        # (UserAttributeSimilarityValidator compares against email and name).
        password = self.cleaned_data.get('password2')
        if password:
            try:
                validate_password(password, self.instance)
            except ValidationError as error:
                self.add_error('password2', error)

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
        return user


class UserChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField(
        help_text='Raw passwords are not stored, so there is no way to see this '
                  'password, but you can change it using the password form.',
    )

    class Meta:
        model = User
        fields = ('email', 'password', 'full_name', 'phone_number', 'email_confirmed', 'is_active', 'is_admin')


class AdminLoginForm(AdminAuthenticationForm):
    """The admin's own login form, able to say that the account is locked."""

    def get_invalid_login_error(self):
        if throttle.is_locked(self.request, self.cleaned_data.get('username', '')):
            return ValidationError(throttle.LOCKED_MESSAGE, code='locked')
        return super().get_invalid_login_error()


class UserLoginForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}))


class UserRegistrationForm(UserCreationForm):
    """Public signup form.

    Inherits the password confirmation and validation from `UserCreationForm`,
    and because it is a ModelForm on a model with `email` unique, a duplicate
    email surfaces as a field error instead of an IntegrityError.
    """

    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )
    password2 = forms.CharField(
        label='Confirm password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )

    class Meta(UserCreationForm.Meta):
        widgets = {
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'full_name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
        }


# ---------------------------------------------------------------------------
# Account section
# ---------------------------------------------------------------------------

def add_bootstrap_classes(form):
    """Give every widget Bootstrap's class, so templates can render fields plainly."""
    for field in form.fields.values():
        css = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
        field.widget.attrs.setdefault('class', css)


class ProfileForm(forms.ModelForm):
    """The details a customer may change about themselves.

    `is_admin` and `is_active` are deliberately absent, so posting them does nothing.
    So is `email`, which decides who can reset the password: see EmailChangeForm.
    """

    class Meta:
        model = User
        fields = ('full_name', 'phone_number')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)


def check_current_password(user, password):
    """Raise ValidationError unless `password` is the user's own. Guesses are limited."""
    if not CURRENT_PASSWORD.hit(user.pk):
        raise ValidationError('Too many wrong passwords. Please wait 15 minutes.', code='locked')
    if not user.check_password(password):
        raise ValidationError('That is not your current password.', code='password_incorrect')
    CURRENT_PASSWORD.forget(user.pk)


class StyledPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)

    def clean_old_password(self):
        password = self.cleaned_data['old_password']
        check_current_password(self.user, password)
        return password


class EmailChangeForm(forms.Form):
    """A new email address, and the password to prove it is the owner asking."""

    new_email = forms.EmailField(label='New email address', max_length=100)
    current_password = forms.CharField(label='Your password', strip=False, widget=forms.PasswordInput(
        attrs={'autocomplete': 'current-password'}))

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)

    def clean_new_email(self):
        email = self.cleaned_data['new_email'].lower()
        if email == self.user.email:
            raise ValidationError('That is already your email address.')
        if User.objects.filter(email=email).exists():
            raise ValidationError('Another account uses that address.')
        return email

    def clean_current_password(self):
        password = self.cleaned_data['current_password']
        check_current_password(self.user, password)
        return password


class StyledPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)


class StyledSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ('label', 'recipient_name', 'phone_number', 'line1', 'line2', 'city', 'postal_code', 'country')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)


class PaymentMethodForm(forms.ModelForm):
    """Saves a label for a way of paying. There is no field for a card number or CVV."""

    class Meta:
        model = PaymentMethod
        fields = ('kind', 'brand', 'nickname', 'last4', 'exp_month', 'exp_year')
        widgets = {
            'last4': forms.TextInput(attrs={
                'inputmode': 'numeric', 'maxlength': 4, 'autocomplete': 'off', 'placeholder': '1234',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Kept unstripped so " 4242" fails the 4-digit check instead of being quietly fixed.
        self.fields['last4'].strip = False
        self.fields['last4'].error_messages['max_length'] = (
            'Enter only the last 4 digits. Never enter a full card number.')
        self.fields['exp_year'].widget.attrs.setdefault('placeholder', str(date.today().year + 3))
        add_bootstrap_classes(self)

    def clean(self):
        cd = super().clean()
        if cd.get('kind') == PaymentMethod.Kind.CARD:
            for name in ('brand', 'exp_month', 'exp_year'):
                if not cd.get(name):
                    self.add_error(name, 'Required for a card.')
            month, year = cd.get('exp_month'), cd.get('exp_year')
            if month and year:
                today = date.today()
                if (year, month) < (today.year, today.month):
                    self.add_error('exp_year', 'This card has expired.')
                elif year > today.year + 20:
                    self.add_error('exp_year', 'Enter a real expiry year.')
        else:
            # Wallets have no brand or expiry; drop whatever was posted.
            cd['brand'], cd['exp_month'], cd['exp_year'] = '', None, None
        return cd
