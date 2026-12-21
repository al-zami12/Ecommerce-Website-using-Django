from django import forms


class Add2CartForm(forms.Form):
    """Quantity, plus one required choice per kind of option the product has (size, colour)."""

    quantity = forms.IntegerField(min_value=1, max_value=9, widget=forms.NumberInput(attrs={'class': 'form-control',
                                                                                            'placeholder': 'quantity'}))

    def __init__(self, *args, product=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.option_kinds = []
        if product is None:
            return
        for kind, label in product.option_choices():
            values = product.option_values(kind)
            self.fields[kind] = forms.ChoiceField(
                label=label, choices=[('', f'Choose {label.lower()}')] + [(v, v) for v in values],
                widget=forms.Select(attrs={'class': 'form-select'}),
            )
            self.option_kinds.append(kind)

    def chosen_options(self):
        return {kind: self.cleaned_data[kind] for kind in self.option_kinds}
