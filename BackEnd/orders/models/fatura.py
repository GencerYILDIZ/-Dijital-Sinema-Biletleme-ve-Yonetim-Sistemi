"""Fatura tablosu (orders_fatura)."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import models
from django.utils import timezone
from .siparis import Siparis


class Fatura(models.Model):
    siparis = models.OneToOneField(Siparis, on_delete=models.PROTECT, related_name="fatura")
    numara = models.CharField(max_length=20, unique=True)
    tarih = models.DateTimeField(default=timezone.now)
    matrah = models.DecimalField(max_digits=10, decimal_places=2)
    kdv_orani = models.PositiveSmallIntegerField(default=20)
    kdv_tutari = models.DecimalField(max_digits=10, decimal_places=2)
    toplam = models.DecimalField(max_digits=10, decimal_places=2)
    pdf = models.FileField(upload_to="faturalar/%Y/%m/", blank=True)

    class Meta:
        verbose_name = "fatura"
        verbose_name_plural = "faturalar"
        ordering = ["-tarih"]

    def __str__(self):
        return self.numara

    @classmethod
    def hesapla(cls, toplam, kdv_orani):
        """KDV dahil toplamdan matrah ve KDV tutarını ayırır."""
        toplam = Decimal(toplam)
        matrah = (toplam * 100 / (100 + kdv_orani)).quantize(Decimal("0.01"), ROUND_HALF_UP)
        return matrah, toplam - matrah

    @classmethod
    def yeni_numara(cls):
        # GİB e-Arşiv biçimine benzer: DCA + yıl + 9 hane sıra
        yil = timezone.localtime().year
        on_ek = f"DCA{yil}"
        son = cls.objects.filter(numara__startswith=on_ek).order_by("-numara").values_list("numara", flat=True).first()
        sira = int(son[len(on_ek):]) + 1 if son else 1
        return f"{on_ek}{sira:09d}"
