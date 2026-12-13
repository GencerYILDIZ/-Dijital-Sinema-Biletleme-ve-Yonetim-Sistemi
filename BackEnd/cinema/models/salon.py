"""Salon tablosu (cinema_salon)."""

import string

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction


class Salon(models.Model):
    ad = models.CharField(max_length=50, unique=True)
    sira_sayisi = models.PositiveSmallIntegerField("sıra sayısı", validators=[MinValueValidator(1), MaxValueValidator(26)])
    sira_basi_koltuk = models.PositiveSmallIntegerField(
        "sıra başına koltuk", validators=[MinValueValidator(1), MaxValueValidator(40)]
    )
    aktif = models.BooleanField(default=True)

    class Meta:
        verbose_name = "salon"
        verbose_name_plural = "salonlar"
        ordering = ["ad"]

    def __str__(self):
        return self.ad

    @property
    def kapasite(self):
        return self.koltuklar.filter(aktif=True).count()

    def koltuklari_olustur(self, eski_boyut=None):
        """
        Sıra/koltuk sayısına göre eksik koltukları oluşturur (A1, A2, ... ). Mevcutları silmez.

        eski_boyut=(sira_sayisi, sira_basi_koltuk) verilirse sadece salon büyütülünce
        yeni eklenen alana koltuk konur. Eski alanda eksik olan yerler, yöneticinin
        bilerek sildiği koltuklardır; onlar geri getirilmez.
        """
        from .koltuk import Koltuk  # Koltuk da Salon'a bağlı olduğu için burada içe aktarılır
        mevcut = set(self.koltuklar.values_list("sira", "numara"))
        eski_sira, eski_kol = eski_boyut or (0, 0)
        yeni = []
        for i, s in enumerate(string.ascii_uppercase[: self.sira_sayisi]):
            for n in range(1, self.sira_basi_koltuk + 1):
                yeni_alan = i >= eski_sira or n > eski_kol
                if yeni_alan and (s, n) not in mevcut:
                    yeni.append(Koltuk(salon=self, sira=s, numara=n))
        Koltuk.objects.bulk_create(yeni)
        return len(yeni)

    def save(self, *args, **kwargs):
        eski_boyut = None
        if self.pk:
            eski_boyut = Salon.objects.filter(pk=self.pk).values_list("sira_sayisi", "sira_basi_koltuk").first()
        with transaction.atomic():
            super().save(*args, **kwargs)
            self.koltuklari_olustur(eski_boyut)
