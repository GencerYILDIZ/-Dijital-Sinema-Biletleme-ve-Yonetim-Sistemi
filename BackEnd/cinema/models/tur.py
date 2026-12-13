"""Tür tablosu (cinema_tur)."""

from django.db import models, transaction
from django.utils.text import slugify


class Tur(models.Model):
    ad = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(max_length=50, unique=True, blank=True)

    class Meta:
        verbose_name = "tür"
        verbose_name_plural = "türler"
        ordering = ["ad"]

    def __str__(self):
        return self.ad

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.ad.replace("ı", "i"))
        super().save(*args, **kwargs)
