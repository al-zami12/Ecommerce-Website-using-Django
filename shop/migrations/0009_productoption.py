import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0008_productimage'),
    ]

    operations = [
        migrations.CreateModel(
            name='ProductOption',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('size', 'Size'), ('colour', 'Colour')], max_length=10)),
                ('value', models.CharField(help_text='For example M, XL, Red or Navy blue.', max_length=50)),
                ('position', models.PositiveSmallIntegerField(default=0, help_text='Lower numbers come first.')),
                ('product', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='options',
                                              to='shop.product')),
            ],
            options={'ordering': ('kind', 'position', 'id')},
        ),
        migrations.AddConstraint(
            model_name='productoption',
            constraint=models.UniqueConstraint(fields=('product', 'kind', 'value'), name='unique_product_option'),
        ),
    ]
