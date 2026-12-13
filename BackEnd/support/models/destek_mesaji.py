"""Destek talebi tablosu (support_destekmesaji)."""

from django.conf import settings
from django.db import models


class DestekMesaji(models.Model):
    YENI = "yeni"
    INCELENIYOR = "inceleniyor"
    COZULDU = "cozuldu"
    DURUMLAR = [(YENI, "Yeni"), (INCELENIYOR, "İnceleniyor"), (COZULDU, "Çözüldü")]

    kullanici = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="destek_mesajlari"
    )
    ad = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    konu = models.CharField(max_length=150)
    mesaj = models.TextField(max_length=3000)
    durum = models.CharField(max_length=15, choices=DURUMLAR, default=YENI, db_index=True)
    admin_notu = models.TextField(blank=True)
    tarih = models.DateTimeField(auto_now_add=True)
    son_hareket = models.DateTimeField("son mesaj", null=True, blank=True, db_index=True)

    class Meta:
        verbose_name = "destek talebi"
        verbose_name_plural = "destek talepleri"
        ordering = ["-tarih"]

    @property
    def talep_no(self):
        return f"DST-{self.id:05d}"

    def __str__(self):
        return f"{self.konu} ({self.get_durum_display()})"

    def to_dict(self):
        return {
            "id": self.id,
            "talep_no": self.talep_no,
            "kullanici_id": self.kullanici_id,
            "kullanici": self.kullanici.ad_soyad if self.kullanici else None,
            "ad": self.ad,
            "email": self.email,
            "konu": self.konu,
            "mesaj": self.mesaj,
            "durum": self.durum,
            "durum_metin": self.get_durum_display(),
            "admin_notu": self.admin_notu,
            "tarih": self.tarih.isoformat(),
            "son_hareket": (self.son_hareket or self.tarih).isoformat(),
        }
