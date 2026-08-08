from django import forms
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from accounts.models import User


class UserCreationForm(forms.ModelForm):
    """Create a user with a confirmed, validated password.

    Used by the admin's "add user" page. `UserRegistrationForm` subclasses it so
    the public signup and the admin enforce exactly the same password rules.
    """

    password1 = forms.CharField(label='password', widget=forms.PasswordInput)
    password2 = forms.CharField(label='confirm password', widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ('email', 'full_name', 'phone_number')

    def clean_password2(self):
        cd = self.cleaned_data
        password1, password2 = cd.get('password1'), cd.get('password2')
        if password1 and password2 and password1 != password2:
            raise ValidationError('passwords must match')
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
        fields = ('email', 'password', 'full_name', 'phone_number', 'is_active', 'is_admin')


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
        label='password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )
    password2 = forms.CharField(
        label='confirm password',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )

    class Meta(UserCreationForm.Meta):
        widgets = {
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'full_name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
        }
