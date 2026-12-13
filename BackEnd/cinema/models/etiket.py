"""Etiket tablosu (cinema_etiket)."""

from django.db import models, transaction


class Etiket(models.Model):
    """Öneri motorunun kullandığı etiketler (ruh hali ve hedef kitle)."""

    GRUP_MOD = "mod"
    GRUP_KITLE = "kitle"
    GRUPLAR = [(GRUP_MOD, "Ruh hali"), (GRUP_KITLE, "Hedef kitle")]

    grup = models.CharField(max_length=10, choices=GRUPLAR)
    slug = models.SlugField(max_length=30, unique=True)
    ad = models.CharField(max_length=40)

    class Meta:
        verbose_name = "öneri etiketi"
        verbose_name_plural = "öneri etiketleri"
        ordering = ["grup", "ad"]

    def __str__(self):
        return f"{self.get_grup_display()}: {self.ad}"
