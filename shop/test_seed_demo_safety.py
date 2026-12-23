"""seed_demo creates an admin whose password is in the README, so it must not run on a live site."""

import io

import pytest
from django.core.management import CommandError, call_command

from accounts.models import User
from shop.management.commands.seed_demo import DEMO_PASSWORD
from shop.models import Product


@pytest.mark.django_db
class TestSeedDemoSafety:
    def test_refuses_with_debug_off(self, settings):
        settings.DEBUG = False

        with pytest.raises(CommandError, match='DEBUG'):
            call_command('seed_demo', stdout=io.StringIO())

        assert not User.objects.exists()
        assert not Product.objects.exists()

    def test_force_makes_new_passwords_and_prints_them(self, settings):
        settings.DEBUG = False
        out = io.StringIO()

        call_command('seed_demo', force=True, stdout=out)

        admin = User.objects.get(email='admin@example.com')
        assert not admin.check_password(DEMO_PASSWORD)
        printed = next(line for line in out.getvalue().splitlines() if 'admin@example.com' in line)
        assert admin.check_password(printed.split(' / ')[1])

    def test_running_it_again_does_not_claim_a_password_it_did_not_set(self, settings):
        settings.DEBUG = False
        call_command('seed_demo', force=True, stdout=io.StringIO())
        before = User.objects.get(email='admin@example.com').password
        out = io.StringIO()

        call_command('seed_demo', force=True, stdout=out)

        assert User.objects.get(email='admin@example.com').password == before
        assert 'admin@example.com / (unchanged)' in out.getvalue()

    def test_uses_the_readme_password_on_your_own_machine(self, settings):
        settings.DEBUG = True

        call_command('seed_demo', stdout=io.StringIO())

        assert User.objects.get(email='admin@example.com').check_password(DEMO_PASSWORD)
