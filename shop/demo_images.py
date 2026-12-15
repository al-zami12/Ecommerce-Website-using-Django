"""Draw the demo catalogue's product images, so the repository ships no photos.

Each image is a plain card: a colour for its category, a large monogram and the
product's name. They are generated into MEDIA_ROOT by `seed_demo`, which keeps
third-party photographs (and their copyright) out of git entirely.
"""

from pathlib import Path

from django.conf import settings
from PIL import Image, ImageDraw, ImageFont

SIZE = 800
PALETTE = {
    'laptops': ((32, 76, 125), (214, 228, 243)),
    'phones': ((86, 52, 133), (232, 222, 245)),
    'kitchen': ((156, 72, 32), (248, 229, 214)),
    'furniture': ((52, 105, 66), (221, 239, 225)),
}
DEFAULT_COLOURS = ((70, 70, 70), (232, 232, 232))


def _font(size):
    return ImageFont.load_default(size=size)


def _monogram(name):
    words = [w for w in name.split() if w[0].isalpha()]
    return ''.join(w[0] for w in words[:2]).upper() or name[:1].upper()


def _centred(draw, y, text, font, fill):
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text(((SIZE - (right - left)) / 2 - left, y), text, font=font, fill=fill)


def draw_product_image(name, category_slug):
    """Return a Pillow image for one product."""
    ink, paper = PALETTE.get(category_slug, DEFAULT_COLOURS)
    image = Image.new('RGB', (SIZE, SIZE), paper)
    draw = ImageDraw.Draw(image)

    radius = 210
    centre = SIZE // 2
    draw.ellipse((centre - radius, centre - radius - 60, centre + radius, centre + radius - 60), fill=ink)
    _centred(draw, centre - 150, _monogram(name), _font(190), paper)
    _centred(draw, SIZE - 170, name, _font(54), ink)
    _centred(draw, SIZE - 95, category_slug.replace('-', ' ').upper(), _font(30), ink)
    return image


def ensure_product_image(slug, name, category_slug):
    """Write the image if it is missing; return its path relative to MEDIA_ROOT."""
    relative = f'products/demo/{slug}.png'
    target = Path(settings.MEDIA_ROOT) / relative
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        draw_product_image(name, category_slug).save(target, optimize=True)
    return relative
