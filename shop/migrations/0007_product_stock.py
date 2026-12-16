from django.db import migrations, models


def stock_existing_products(apps, schema_editor):
    # Products already on sale keep selling after the upgrade: they start with
    # 10 units each. Adjust the real numbers in the admin's product list.
    apps.get_model('shop', 'Product').objects.update(stock=10)


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0006_alter_review_unique_together_alter_product_price_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='stock',
            field=models.PositiveIntegerField(default=0, help_text='Units on hand. Placing an order takes them off.'),
        ),
        migrations.RunPython(stock_existing_products, migrations.RunPython.noop),
    ]
