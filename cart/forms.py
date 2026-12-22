from django import forms
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _


class Add2CartForm(forms.Form):
    """Quantity, plus one required choice per kind of option the product has (size, colour)."""

    quantity = forms.IntegerField(
        label=_('Quantity'), min_value=1, max_value=9,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': _('quantity')}),
    )

    def __init__(self, *args, product=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.option_kinds = []
        if product is None:
            return
        for kind, label in product.option_choices():
            prompt = gettext('Choose %(option)s') % {'option': str(label).lower()}
            self.fields[kind] = forms.ChoiceField(
                label=label,
                choices=[('', prompt)] + [(value, value) for value in product.option_values(kind)],
                widget=forms.Select(attrs={'class': 'form-select'}),
            )
            self.option_kinds.append(kind)

    def chosen_options(self):
        return {kind: self.cleaned_data[kind] for kind in self.option_kinds}
