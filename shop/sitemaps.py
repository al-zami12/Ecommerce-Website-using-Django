"""sitemap.xml: the pages search engines should know about.

Only public pages: the catalogue, its categories and visible products. Cart,
checkout and account pages are personal and stay out (robots.txt says so too).
"""

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from shop.models import Category, Product


class HomeSitemap(Sitemap):
    changefreq = 'daily'
    priority = 1.0

    def items(self):
        return ['shop:home']

    def location(self, item):
        return reverse(item)


class CategorySitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.6

    def items(self):
        return Category.objects.order_by('name')


class ProductSitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return Product.objects.available().order_by('id')

    def lastmod(self, product):
        return product.updated


SITEMAPS = {'home': HomeSitemap, 'categories': CategorySitemap, 'products': ProductSitemap}
