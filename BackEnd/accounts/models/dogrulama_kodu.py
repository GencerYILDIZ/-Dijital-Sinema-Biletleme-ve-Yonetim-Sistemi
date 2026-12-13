"""Doğrulama kodu tablosu (accounts_dogrulamakodu)."""

import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone


class DogrulamaKodu(models.Model):
    """E-posta ile gönderilen 6 haneli tek kullanımlık kodlar (kayıt doğrulama, 2FA girişi, 2FA açma onayı)."""

    AMAC_KAYIT = "kayit"
    AMAC_GIRIS = "giris"
    AMAC_2FA_AC = "iki_fa_ac"
    AMACLAR = [(AMAC_KAYIT, "E-posta doğrulama"), (AMAC_GIRIS, "2FA giriş"), (AMAC_2FA_AC, "2FA açma onayı")]

    kullanici = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="kodlar")
    amac = models.CharField(max_length=10, choices=AMACLAR)
    kod_hash = models.CharField(max_length=128)
    olusturma = models.DateTimeField(auto_now_add=True)
    bitis = models.DateTimeField()
    deneme = models.PositiveSmallIntegerField(default=0)
    kullanildi = models.BooleanField(default=False)

    class Meta:
        verbose_name = "doğrulama kodu"
        verbose_name_plural = "doğrulama kodları"
        indexes = [models.Index(fields=["kullanici", "amac", "kullanildi"])]

    @classmethod
    def olustur(cls, kullanici, amac):
        """Eski kodları geçersiz kılar, yeni kod üretir. Düz kodu döndürür (sadece e-postaya gider)."""
        cls.objects.filter(kullanici=kullanici, amac=amac, kullanildi=False).update(kullanildi=True)
        kod = f"{secrets.randbelow(10**6):06d}"
        cls.objects.create(
            kullanici=kullanici,
            amac=amac,
            kod_hash=make_password(kod),
            bitis=timezone.now() + settings.DUCKCINE["DOGRULAMA_KODU_SURESI"],
        )
        return kod

    @classmethod
    def dogrula(cls, kullanici, amac, kod):
        """(başarılı_mı, hata_mesajı) döndürür."""
        kayit = (
            cls.objects.filter(kullanici=kullanici, amac=amac, kullanildi=False).order_by("-olusturma").first()
        )
        if not kayit:
            return False, "Geçerli bir kod bulunamadı. Lütfen yeni kod isteyin."
        if kayit.bitis < timezone.now():
            kayit.kullanildi = True
            kayit.save(update_fields=["kullanildi"])
            return False, "Kodun süresi doldu. Lütfen yeni kod isteyin."
        if kayit.deneme >= settings.DUCKCINE["DOGRULAMA_KODU_DENEME"]:
            kayit.kullanildi = True
            kayit.save(update_fields=["kullanildi"])
            return False, "Çok fazla hatalı deneme. Lütfen yeni kod isteyin."
        if not check_password(str(kod).strip(), kayit.kod_hash):
            kayit.deneme += 1
            kayit.save(update_fields=["deneme"])
            return False, "Kod hatalı."
        kayit.kullanildi = True
        kayit.save(update_fields=["kullanildi"])
        return True, None
