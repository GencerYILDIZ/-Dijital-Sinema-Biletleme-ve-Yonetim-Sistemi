# Site bakiyesi (iptal iadesi bakiyeye) ve kaldırılan giriş kayıtları arşivi

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0004_kiosk_durum"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="siparis",
            name="bakiye_tutari",
            field=models.DecimalField(
                decimal_places=2, default=0, help_text="Tutarın site bakiyesinden ödenen kısmı", max_digits=10
            ),
        ),
        migrations.CreateModel(
            name="BakiyeHareketi",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tutar", models.DecimalField(decimal_places=2, help_text="+ bakiyeye eklenen, − bakiyeden harcanan", max_digits=10)),
                ("tur", models.CharField(choices=[("iade", "Bilet iadesi"), ("odeme", "Bilet ödemesi"), ("duzeltme", "Düzeltme")], max_length=10)),
                ("aciklama", models.CharField(blank=True, max_length=200)),
                ("olusturma", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("bilet", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="bakiye_hareketleri", to="orders.bilet")),
                ("kullanici", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="bakiye_hareketleri", to=settings.AUTH_USER_MODEL)),
                ("siparis", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="bakiye_hareketleri", to="orders.siparis")),
            ],
            options={
                "verbose_name": "bakiye hareketi",
                "verbose_name_plural": "bakiye hareketleri",
                "ordering": ["-olusturma", "-id"],
            },
        ),
        migrations.AddField(
            model_name="giriskaydi",
            name="kaldirildi",
            field=models.BooleanField(db_index=True, default=False, help_text="Canlı akıştan kaldırıldı (arşivde)"),
        ),
        migrations.AddField(
            model_name="giriskaydi",
            name="kaldirma",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="GirisAyari",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("otomatik_sil", models.BooleanField(default=False)),
                ("sure_saat", models.PositiveSmallIntegerField(default=24)),
            ],
            options={
                "verbose_name": "giriş kaydı ayarı",
                "verbose_name_plural": "giriş kaydı ayarı",
            },
        ),
    ]
