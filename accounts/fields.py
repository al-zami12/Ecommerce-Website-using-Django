from django.db import models


class LowercaseEmailField(models.EmailField):
    """An email address, always stored and looked up in lower case.

    Mail providers ignore capitals, so Buyer@example.com and buyer@example.com
    are one person. Doing this in the field covers every form, login and query.
    """

    def to_python(self, value):
        return self._lower(super().to_python(value))

    def get_prep_value(self, value):
        return self._lower(super().get_prep_value(value))

    def pre_save(self, model_instance, add):
        value = self._lower(super().pre_save(model_instance, add))
        setattr(model_instance, self.attname, value)
        return value

    @staticmethod
    def _lower(value):
        return value.lower() if isinstance(value, str) else value
