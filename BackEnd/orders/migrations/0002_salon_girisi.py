# Salon girişi: bilet kullanım zamanı, kiosk cihazları ve giriş kayıtları

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="bilet",
            name="giris_zamani",
            field=models.DateTimeField(
                blank=True,
                help_text="Salon girişinde (kiosk veya görevli) onaylandığı an; bilet bir kez kullanılır",
                null=True,
            ),
        ),
        migrations.CreateModel(
            name="KioskCihazi",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ad", models.CharField(max_length=60)),
                ("anahtar_ozeti", models.CharField(editable=False, max_length=64, unique=True)),
                ("aktif", models.BooleanField(db_index=True, default=True)),
                ("olusturma", models.DateTimeField(auto_now_add=True)),
                ("son_kullanim", models.DateTimeField(blank=True, null=True)),
                ("kapatma", models.DateTimeField(blank=True, null=True)),
                (
                    "olusturan",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "kiosk cihazı",
                "verbose_name_plural": "kiosk cihazları",
                "ordering": ["-aktif", "-olusturma"],
            },
        ),
        migrations.CreateModel(
            name="GirisKaydi",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("zaman", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("girilen", models.CharField(blank=True, max_length=40)),
                (
                    "sonuc",
                    models.CharField(
                        choices=[
                            ("onaylandi", "Onaylandı"),
                            ("kullanilmis", "Daha önce kullanılmış"),
                            ("iptal", "İptal edilmiş bilet"),
                            ("odenmemis", "Ödemesi tamamlanmamış"),
                            ("erken", "Giriş henüz açılmadı"),
                            ("gec", "Seans sona ermiş"),
                            ("bulunamadi", "Bilet bulunamadı"),
                            ("gecersiz_qr", "Geçersiz QR kod"),
                        ],
                        db_index=True,
                        max_length=15,
                    ),
                ),
                ("yontem", models.CharField(choices=[("kiosk", "Kiosk"), ("gorevli", "Görevli")], max_length=10)),
                (
                    "bilet",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="girisler",
                        to="orders.bilet",
                    ),
                ),
                (
                    "gorevli",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "kiosk",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="kayitlar",
                        to="orders.kioskcihazi",
                    ),
                ),
            ],
            options={
                "verbose_name": "giriş kaydı",
                "verbose_name_plural": "giriş kayıtları",
                "ordering": ["-zaman", "-id"],
            },
        ),
    ]
