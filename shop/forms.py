from django import forms
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext_lazy

from .models import Review


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['rating', 'comment']
        widgets = {
            'rating': forms.Select(choices=[(i, ngettext_lazy('%(count)d Star', '%(count)d Stars', i) % {'count': i})
                                            for i in range(1, 6)]),
            'comment': forms.Textarea(attrs={'rows': 3, 'placeholder': _('Write your review...')}),
        }
        labels = {'rating': _('Rating'), 'comment': _('Comment')}
