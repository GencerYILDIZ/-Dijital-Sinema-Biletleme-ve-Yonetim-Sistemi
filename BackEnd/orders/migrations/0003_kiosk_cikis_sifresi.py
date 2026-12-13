# Kiosk modundan çıkış şifresi (yönetici kiosku başlatırken belirler)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0002_salon_girisi"),
    ]

    operations = [
        migrations.AddField(
            model_name="kioskcihazi",
            name="cikis_sifresi",
            field=models.CharField(
                blank=True,
                editable=False,
                help_text="Kiosk modundan çıkış şifresinin özeti (şifrenin kendisi saklanmaz)",
                max_length=128,
            ),
        ),
    ]
