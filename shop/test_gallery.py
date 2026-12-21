"""Products can have a photo gallery as well as their main image."""

import pytest

from shop.models import ProductImage


@pytest.mark.django_db
class TestGallery:
    def test_one_image_shows_no_carousel(self, client, product):
        page = client.get(product.get_absolute_url()).content.decode()

        assert 'productGallery' not in page

    def test_gallery_photos_follow_the_main_image_in_order(self, client, product):
        ProductImage.objects.create(product=product, image='products/gallery/back.png', position=2)
        ProductImage.objects.create(product=product, image='products/gallery/side.png', position=1,
                                    alt_text='The widget from the side')

        page = client.get(product.get_absolute_url()).content.decode()

        assert 'data-gallery-count="3"' in page
        assert page.index('side.png') < page.index('back.png')
        assert 'alt="The widget from the side"' in page

    def test_admin_edits_photos_on_the_product_page(self, client, admin_user_account, product):
        client.force_login(admin_user_account)

        page = client.get(f'/admin/shop/product/{product.pk}/change/').content.decode()

        assert 'images-TOTAL_FORMS' in page
