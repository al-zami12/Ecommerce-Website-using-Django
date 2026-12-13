from django.db import migrations, models
import django.db.models.deletion


def copy_product_names(apps, schema_editor):
    OrderItem = apps.get_model('orders', 'OrderItem')
    for item in OrderItem.objects.select_related('product').filter(product_name=''):
        item.product_name = item.product.name
        item.save(update_fields=['product_name'])


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0005_order_coupon_alter_coupon_discount_and_more'),
        ('shop', '0006_alter_review_unique_together_alter_product_price_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='orderitem',
            name='product_name',
            field=models.CharField(default='', help_text='The product name when it was ordered.', max_length=200),
            preserve_default=False,
        ),
        migrations.RunPython(copy_product_names, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='orderitem',
            name='product',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, related_name='order_items', to='shop.product',
            ),
        ),
        migrations.AlterField(
            model_name='orderitem',
            name='quantity',
            field=models.PositiveSmallIntegerField(default=1),
        ),
    ]
