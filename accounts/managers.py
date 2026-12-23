from django.contrib.auth.models import BaseUserManager


class MyUserManager(BaseUserManager):
    def create_user(self, email, full_name, phone_number, password=None, email_confirmed=False):
        if not email:
            raise ValueError('Users must have an email address.')
        if not full_name:
            raise ValueError('Users must have a full name.')

        user = self.model(email=self.normalize_email(email), phone_number=phone_number, full_name=full_name,
                          email_confirmed=email_confirmed)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, full_name, phone_number, password=None):
        user = self.model(email=self.normalize_email(email), phone_number=phone_number, full_name=full_name)
        user.set_password(password)
        user.is_admin = True
        user.email_confirmed = True   # made at the command line, not by a visitor
        user.save(using=self._db)
        return user
