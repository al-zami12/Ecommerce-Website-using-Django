"""Friendly error pages, rendered the way Django renders them with DEBUG off."""

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.views.defaults import page_not_found, permission_denied, server_error


@pytest.mark.django_db
class TestErrorPages:
    def test_404_page(self):
        response = page_not_found(RequestFactory().get('/missing/'), Exception())

        assert response.status_code == 404
        assert "We couldn't find that page" in response.content.decode()

    def test_403_page(self):
        response = permission_denied(RequestFactory().get('/'), Exception())

        assert response.status_code == 403
        assert "You can't open this page" in response.content.decode()

    def test_500_page_needs_no_context(self):
        response = server_error(RequestFactory().get('/'))

        assert response.status_code == 500
        assert 'Something went wrong on our side' in response.content.decode()

    def test_500_page_does_not_extend_the_layout(self):
        assert 'navbar' not in render_to_string('500.html')
