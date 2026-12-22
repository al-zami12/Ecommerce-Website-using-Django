"""Visitors can switch the shop between English and Bangla."""

import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestLanguages:
    def test_english_by_default(self, client):
        page = client.get(reverse('shop:home')).content.decode()

        assert '<html lang="en">' in page
        assert 'name="language"' in page

    def test_switching_remembers_the_choice_and_returns_to_the_page(self, client, product):
        response = client.post(reverse('set_language'), {'language': 'bn', 'next': product.get_absolute_url()})

        assert response.status_code == 302 and response['Location'] == product.get_absolute_url()
        assert '<html lang="bn">' in client.get(reverse('shop:home')).content.decode()

    def test_the_browser_language_is_used_for_new_visitors(self, client):
        page = client.get(reverse('shop:home'), HTTP_ACCEPT_LANGUAGE='bn-BD,bn;q=0.9').content.decode()

        assert '<html lang="bn">' in page
