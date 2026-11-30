from django.db import migrations


def set_sample_flower_colors(apps, schema_editor):
    Product = apps.get_model("marketplace", "Product")
    samples = [
        ("Алматы", "Мята и пион", "Пионовый этюд", ["white", "pink"]),
        ("Алматы", "Мята и пион", "Розовое письмо", ["pink"]),
        ("Алматы", "Белая ветка", "Белое утро", ["white"]),
        ("Астана", "Мята и пион", "Нежный комплимент", ["pink"]),
        ("Астана", "Белая ветка", "Тюльпаны к чаю", ["white"]),
    ]
    products = Product.objects.using(schema_editor.connection.alias).filter(
        colors=[], shop__owner__username="+77000000002",
    )
    for city, shop, title, colors in samples:
        products.filter(shop__city__name=city, shop__name=shop, title=title).update(colors=colors)


class Migration(migrations.Migration):
    dependencies = [("marketplace", "0022_product_colors_shop_social_links")]
    operations = [migrations.RunPython(set_sample_flower_colors, migrations.RunPython.noop)]
