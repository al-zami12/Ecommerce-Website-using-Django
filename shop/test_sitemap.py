"""sitemap.xml and robots.txt for search engines."""

import pytest


@pytest.mark.django_db
class TestSitemap:
    def test_lists_visible_products_and_categories(self, client, product, category, make_product):
        hidden = make_product('hidden-thing', status=False)

        xml = client.get('/sitemap.xml').content.decode()

        assert product.get_absolute_url() in xml
        assert category.get_absolute_url() in xml
        assert hidden.get_absolute_url() not in xml
        assert '<lastmod>' in xml

    def test_robots_points_at_the_sitemap_and_hides_private_pages(self, client):
        response = client.get('/robots.txt')

        assert response['Content-Type'].startswith('text/plain')
        body = response.content.decode()
        assert 'Sitemap: http://testserver/sitemap.xml' in body
        assert 'Disallow: /cart/' in body and 'Disallow: /accounts/' in body
