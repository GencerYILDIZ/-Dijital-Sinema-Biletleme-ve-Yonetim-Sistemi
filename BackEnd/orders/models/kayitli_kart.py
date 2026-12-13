"""Kayıtlı kart tablosu (orders_kayitlikart)."""

from django.conf import settings
from django.db import models


class KayitliKart(models.Model):
    """Kart numarası/CVV asla tutulmaz; sadece sağlayıcının verdiği token ve görüntüleme bilgileri."""

    kullanici = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="kartlar")
    saglayici = models.CharField(max_length=20)
    token = models.CharField("sağlayıcı kart token'ı", max_length=200)
    kart_adi = models.CharField(max_length=50, blank=True)
    son4 = models.CharField(max_length=4)
    son_kullanma_ay = models.PositiveSmallIntegerField()
    son_kullanma_yil = models.PositiveSmallIntegerField()
    marka = models.CharField(max_length=20, blank=True)
    olusturma = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "kayıtlı kart"
        verbose_name_plural = "kayıtlı kartlar"
        ordering = ["-olusturma"]
        constraints = [models.UniqueConstraint(fields=["saglayici", "token"], name="kart_token_tekil")]

    def __str__(self):
        return f"{self.kart_adi or self.marka} •••• {self.son4}"

    def to_dict(self):
        return {
            "id": self.id,
            "kart_adi": self.kart_adi,
            "son4": self.son4,
            "maskeli": f"•••• {self.son4}",
            "son_kullanma": f"{self.son_kullanma_ay:02d}/{self.son_kullanma_yil % 100:02d}",
            "marka": self.marka,
        }
