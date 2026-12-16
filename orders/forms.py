from django import forms

from accounts.forms import add_bootstrap_classes


class CouponForm(forms.Form):
    code = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))


class CheckoutForm(forms.Form):
    """Where the order goes. The fields mirror accounts.Address."""

    ship_name = forms.CharField(label='Recipient name', max_length=100)
    ship_phone = forms.CharField(label='Phone number', max_length=20)
    ship_line1 = forms.CharField(label='Address line 1', max_length=200)
    ship_line2 = forms.CharField(label='Address line 2', max_length=200, required=False)
    ship_city = forms.CharField(label='City', max_length=100)
    ship_postal_code = forms.CharField(label='Postal code', max_length=20, required=False)
    ship_country = forms.CharField(label='Country', max_length=100, initial='Bangladesh')
    save_address = forms.BooleanField(label='Save this address to my account', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)
        self.fields['save_address'].widget.attrs['class'] = 'form-check-input'

    @staticmethod
    def initial_from(address):
        """Form initial data from a saved accounts.Address."""
        return {
            'ship_name': address.recipient_name, 'ship_phone': address.phone_number,
            'ship_line1': address.line1, 'ship_line2': address.line2, 'ship_city': address.city,
            'ship_postal_code': address.postal_code, 'ship_country': address.country,
        }
