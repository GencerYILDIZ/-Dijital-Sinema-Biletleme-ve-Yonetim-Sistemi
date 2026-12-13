# Kiosk yönetimi: geçici duraklatma ve listeden silme

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0003_kiosk_cikis_sifresi"),
    ]

    operations = [
        migrations.AddField(
            model_name="kioskcihazi",
            name="duraklatildi",
            field=models.BooleanField(default=False, help_text="Geçici olarak durduruldu; ekranda 'hizmet dışı' yazar"),
        ),
        migrations.AddField(
            model_name="kioskcihazi",
            name="silindi",
            field=models.BooleanField(
                db_index=True, default=False, help_text="Listeden kaldırıldı (giriş kayıtları korunur)"
            ),
        ),
    ]
