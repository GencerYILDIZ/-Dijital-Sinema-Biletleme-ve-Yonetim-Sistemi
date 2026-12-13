"""Bildirim tablosu (accounts_bildirim)."""

from django.conf import settings
from django.db import models


class Bildirim(models.Model):
    TURLER = [("bilet", "Bilet"), ("iptal", "İptal"), ("sistem", "Sistem"), ("destek", "Destek")]

    kullanici = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bildirimler")
    tur = models.CharField(max_length=10, choices=TURLER, default="sistem")
    baslik = models.CharField(max_length=120)
    metin = models.TextField()
    okundu = models.BooleanField(default=False)
    hedef = models.CharField(max_length=60, blank=True, help_text="Tıklanınca açılacak yer, ör. destek:12")
    tarih = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "bildirim"
        verbose_name_plural = "bildirimler"
        ordering = ["-tarih"]

    def __str__(self):
        return f"{self.kullanici}: {self.baslik}"

    def to_dict(self):
        return {
            "id": self.id,
            "tur": self.tur,
            "baslik": self.baslik,
            "metin": self.metin,
            "okundu": self.okundu,
            "hedef": self.hedef,
            "tarih": self.tarih.isoformat(),
        }

    @classmethod
    def gonder(cls, kullanici, baslik, metin, tur="sistem", hedef=""):
        return cls.objects.create(kullanici=kullanici, baslik=baslik, metin=metin, tur=tur, hedef=hedef)
