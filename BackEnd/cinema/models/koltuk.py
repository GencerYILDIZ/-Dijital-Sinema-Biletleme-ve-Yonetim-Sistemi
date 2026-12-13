"""Koltuk tablosu (cinema_koltuk)."""

from django.db import models, transaction
from .salon import Salon


class Koltuk(models.Model):
    salon = models.ForeignKey(Salon, on_delete=models.CASCADE, related_name="koltuklar")
    sira = models.CharField("sıra", max_length=2)
    numara = models.PositiveSmallIntegerField()
    aktif = models.BooleanField(default=True, help_text="Bozuk/kaldırılmış koltukları pasif yapın")

    class Meta:
        verbose_name = "koltuk"
        verbose_name_plural = "koltuklar"
        ordering = ["salon", "sira", "numara"]
        constraints = [models.UniqueConstraint(fields=["salon", "sira", "numara"], name="koltuk_salonda_tekil")]

    def __str__(self):
        return f"{self.salon.ad} {self.kod}"

    @property
    def kod(self):
        return f"{self.sira}{self.numara}"
