"""The Bangla translation is compiled and shows up when Bangla is chosen."""

import polib
import pytest
from django.conf import settings
from django.urls import reverse

PO = settings.BASE_DIR / 'locale' / 'bn' / 'LC_MESSAGES' / 'django.po'


@pytest.fixture
def bangla(client):
    client.post(reverse('set_language'), {'language': 'bn'})
    return client


def test_every_string_is_translated_and_none_is_fuzzy():
    po = polib.pofile(str(PO))

    assert po.untranslated_entries() == []
    assert po.fuzzy_entries() == []


def test_the_compiled_file_matches_the_po():
    mo = polib.mofile(str(PO.with_suffix('.mo')))
    po = polib.pofile(str(PO))

    assert {e.msgid: e.msgstr for e in mo if not e.msgid_plural} == \
           {e.msgid: e.msgstr for e in po if not e.msgid_plural}, 'run python manage.py compilemessages'


def test_placeholders_survive_translation():
    for entry in polib.pofile(str(PO)):
        for placeholder in ('%(name)s', '%(query)s', '%(stock)', '%(login_url)s', '%(next)s', '%(quantity)d'):
            if placeholder in entry.msgid:
                assert placeholder in entry.msgstr, entry.msgid


@pytest.mark.django_db
class TestBanglaPages:
    def test_catalogue(self, bangla, product):
        page = bangla.get(reverse('shop:home')).content.decode()

        assert 'অনলাইন শপে স্বাগতম' in page            # Welcome to Online Shop
        assert 'দাম: কম থেকে বেশি' in page              # sort option
        assert '<option value="bn" lang="bn" selected>' in page

    def test_product_page_and_add_to_cart_message(self, bangla, product):
        page = bangla.get(product.get_absolute_url()).content.decode()
        assert 'কার্টে যোগ করুন' in page                 # Add to Cart

        response = bangla.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1}, follow=True)

        assert f'{product.name} আপনার কার্টে যোগ করা হয়েছে।' in response.content.decode()

    def test_prices_keep_their_format(self, bangla, product):
        page = bangla.get(product.get_absolute_url()).content.decode()

        assert '৳19.99' in page
