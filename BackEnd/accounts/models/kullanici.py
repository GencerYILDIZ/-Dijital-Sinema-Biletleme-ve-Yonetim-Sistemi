"""Kullanıcı tablosu (accounts_kullanici)."""

from django.contrib.auth.models import AbstractUser
from django.db import models


class Kullanici(AbstractUser):
    AVATARLAR = [
        ("kedi1", "Sarman kedi"),
        ("kedi2", "Siyah kedi"),
        ("kedi3", "Tekir kedi"),
        ("kedi4", "Beyaz kedi"),
    ]

    email = models.EmailField("e-posta", unique=True)
    ad_soyad = models.CharField("ad soyad", max_length=120)
    avatar = models.CharField(max_length=10, choices=AVATARLAR, default="kedi2")
    telefon = models.CharField(max_length=20, blank=True)
    email_dogrulandi = models.BooleanField("e-posta doğrulandı", default=False)
    iki_fa_aktif = models.BooleanField("2FA aktif", default=False)
    kvkk_onay_tarihi = models.DateTimeField("KVKK onay tarihi", null=True, blank=True)
    sozlesme_onay_tarihi = models.DateTimeField("kullanım sözleşmesi onay tarihi", null=True, blank=True)
    # Sitede en son ne zaman işlem yaptı (core.middleware.SonGorulmeMiddleware günceller).
    # Son CEVRIMICI_SANIYE içinde görülen kullanıcı "çevrimiçi" sayılır.
    son_gorulme = models.DateTimeField("son görülme", null=True, blank=True, db_index=True)

    REQUIRED_FIELDS = ["email"]

    class Meta:
        verbose_name = "kullanıcı"
        verbose_name_plural = "kullanıcılar"

    def __str__(self):
        return self.ad_soyad or self.username

    @property
    def rol(self):
        return "admin" if self.is_staff else "uye"

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        if not self.ad_soyad:
            self.ad_soyad = (f"{self.first_name} {self.last_name}".strip()) or self.username
        super().save(*args, **kwargs)
