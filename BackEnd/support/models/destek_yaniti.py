"""Destek yanıtı tablosu (support_destekyaniti)."""

from django.conf import settings
from django.db import models
from .destek_mesaji import DestekMesaji


class DestekYaniti(models.Model):
    """Destek talebindeki sohbet mesajları (talebin ilk mesajı DestekMesaji.mesaj alanındadır)."""

    KULLANICI = "kullanici"
    DESTEK = "destek"
    SISTEM = "sistem"
    YAZANLAR = [(KULLANICI, "Kullanıcı"), (DESTEK, "Destek ekibi"), (SISTEM, "Otomatik")]

    talep = models.ForeignKey(DestekMesaji, on_delete=models.CASCADE, related_name="yanitlar")
    yazan = models.CharField(max_length=10, choices=YAZANLAR)
    yazar = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    metin = models.TextField(max_length=3000)
    okundu = models.BooleanField(default=False, help_text="Karşı taraf okudu mu")
    tarih = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "destek yanıtı"
        verbose_name_plural = "destek yanıtları"
        ordering = ["tarih", "id"]

    def to_dict(self):
        ad = {"destek": "DuckCine Destek", "sistem": "DuckCine Destek"}.get(self.yazan)
        return {
            "id": self.id,
            "yazan": self.yazan,
            "ad": ad or (self.talep.ad or "Kullanıcı"),
            # Admin panelinde yanıtı hangi yöneticinin yazdığı görünür (kullanıcıya gösterilmez)
            "yazar_adi": (self.yazar.ad_soyad or self.yazar.username) if self.yazan == self.DESTEK and self.yazar else "",
            "metin": self.metin,
            "tarih": self.tarih.isoformat(),
        }
