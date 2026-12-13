"""Salon girişi tabloları: kiosk cihazları (orders_kioskcihazi) ve giriş kayıtları (orders_giriskaydi)."""

import hashlib
import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone


def anahtar_ozeti(anahtar):
    """Kiosk anahtarının veritabanında saklanan SHA-256 özeti (anahtarın kendisi saklanmaz)."""
    return hashlib.sha256((anahtar or "").encode("utf-8")).hexdigest()


class KioskCihazi(models.Model):
    """Salon önündeki bilet doğrulama bilgisayarı. Sadece bilet doğrulayabilir; yönetici yetkisi yoktur."""

    ad = models.CharField(max_length=60)
    anahtar_ozeti = models.CharField(max_length=64, unique=True, editable=False)
    cikis_sifresi = models.CharField(
        max_length=128, blank=True, editable=False, help_text="Kiosk modundan çıkış şifresinin özeti (şifrenin kendisi saklanmaz)"
    )
    aktif = models.BooleanField(default=True, db_index=True)
    duraklatildi = models.BooleanField(default=False, help_text="Geçici olarak durduruldu; ekranda 'hizmet dışı' yazar")
    silindi = models.BooleanField(default=False, db_index=True, help_text="Listeden kaldırıldı (giriş kayıtları korunur)")
    olusturan = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    olusturma = models.DateTimeField(auto_now_add=True)
    son_kullanim = models.DateTimeField(null=True, blank=True)
    kapatma = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "kiosk cihazı"
        verbose_name_plural = "kiosk cihazları"
        ordering = ["-aktif", "-olusturma"]

    def __str__(self):
        return self.ad

    @classmethod
    def olustur(cls, ad, olusturan, cikis_sifresi):
        """Yeni kiosk açar. (cihaz, anahtar) döndürür; anahtar sadece bu an bir kez görünür."""
        anahtar = secrets.token_urlsafe(32)
        cihaz = cls.objects.create(
            ad=ad, anahtar_ozeti=anahtar_ozeti(anahtar), olusturan=olusturan, cikis_sifresi=make_password(cikis_sifresi)
        )
        return cihaz, anahtar

    def cikis_sifresi_dogru_mu(self, sifre):
        return bool(self.cikis_sifresi) and check_password(sifre or "", self.cikis_sifresi)

    @classmethod
    def anahtarla_bul(cls, anahtar):
        if not anahtar or len(anahtar) > 100:
            return None
        return cls.objects.filter(anahtar_ozeti=anahtar_ozeti(anahtar), aktif=True, silindi=False).first()

    def kapat(self):
        self.aktif = False
        self.duraklatildi = False
        self.kapatma = timezone.now()
        self.save(update_fields=["aktif", "duraklatildi", "kapatma"])

    def yeniden_ac(self):
        """Kapatılmış kiosku yeni bir anahtarla açar (eski cihaz anahtarı geçersiz kalır). Yeni anahtarı döndürür."""
        anahtar = secrets.token_urlsafe(32)
        self.anahtar_ozeti = anahtar_ozeti(anahtar)
        self.aktif = True
        self.duraklatildi = False
        self.kapatma = None
        self.son_kullanim = None
        self.save(update_fields=["anahtar_ozeti", "aktif", "duraklatildi", "kapatma", "son_kullanim"])
        return anahtar

    def sil(self):
        """Listeden kaldırır; giriş kayıtlarında kiosk adı görünmeye devam eder."""
        self.silindi = True
        self.aktif = False
        self.duraklatildi = False
        self.kapatma = self.kapatma or timezone.now()
        self.save(update_fields=["silindi", "aktif", "duraklatildi", "kapatma"])

    def to_dict(self):
        return {
            "id": self.id,
            "ad": self.ad,
            "aktif": self.aktif,
            "duraklatildi": self.duraklatildi,
            "durum": "duraklatildi" if self.aktif and self.duraklatildi else ("calisiyor" if self.aktif else "kapali"),
            "olusturan": getattr(self.olusturan, "ad_soyad", "") or "",
            "olusturma": self.olusturma.isoformat(),
            "son_kullanim": self.son_kullanim.isoformat() if self.son_kullanim else None,
        }


class GirisKaydi(models.Model):
    """Kiosk veya görevli ekranında yapılan her bilet okutma denemesi (onaylanan ve reddedilen)."""

    ONAYLANDI = "onaylandi"
    KULLANILMIS = "kullanilmis"
    IPTAL = "iptal"
    ODENMEMIS = "odenmemis"
    ERKEN = "erken"
    GEC = "gec"
    BULUNAMADI = "bulunamadi"
    GECERSIZ_QR = "gecersiz_qr"
    SONUCLAR = [
        (ONAYLANDI, "Onaylandı"),
        (KULLANILMIS, "Daha önce kullanılmış"),
        (IPTAL, "İptal edilmiş bilet"),
        (ODENMEMIS, "Ödemesi tamamlanmamış"),
        (ERKEN, "Giriş henüz açılmadı"),
        (GEC, "Seans sona ermiş"),
        (BULUNAMADI, "Bilet bulunamadı"),
        (GECERSIZ_QR, "Geçersiz QR kod"),
    ]

    KIOSK = "kiosk"
    GOREVLI = "gorevli"
    YONTEMLER = [(KIOSK, "Kiosk"), (GOREVLI, "Görevli")]

    zaman = models.DateTimeField(default=timezone.now, db_index=True)
    bilet = models.ForeignKey("orders.Bilet", on_delete=models.SET_NULL, null=True, blank=True, related_name="girisler")
    girilen = models.CharField(max_length=40, blank=True)
    sonuc = models.CharField(max_length=15, choices=SONUCLAR, db_index=True)
    yontem = models.CharField(max_length=10, choices=YONTEMLER)
    kiosk = models.ForeignKey(KioskCihazi, on_delete=models.SET_NULL, null=True, blank=True, related_name="kayitlar")
    gorevli = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    kaldirildi = models.BooleanField(default=False, db_index=True, help_text="Canlı akıştan kaldırıldı (arşivde)")
    kaldirma = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "giriş kaydı"
        verbose_name_plural = "giriş kayıtları"
        ordering = ["-zaman", "-id"]

    def __str__(self):
        return f"{self.girilen} – {self.get_sonuc_display()}"

    def to_dict(self):
        b = self.bilet
        bilet = None
        if b is not None:
            s = b.seans
            yerel = timezone.localtime(s.baslangic)
            bilet = {
                "bilet_no": b.bilet_no,
                "kisi": b.kullanici.ad_soyad or b.kullanici.username,
                "film": s.film.ad,
                "salon": s.salon.ad,
                "salon_id": s.salon_id,
                "koltuk": b.koltuk.kod,
                "seans": yerel.strftime("%d.%m %H:%M"),
            }
        if self.yontem == self.KIOSK:
            kaynak = f"Kiosk · {self.kiosk.ad}" if self.kiosk else "Kiosk"
        else:
            kaynak = f"Görevli · {self.gorevli.ad_soyad or self.gorevli.username}" if self.gorevli else "Görevli"
        return {
            "id": self.id,
            "zaman": self.zaman.isoformat(),
            "saat": timezone.localtime(self.zaman).strftime("%H:%M:%S"),
            "girilen": self.girilen,
            "sonuc": self.sonuc,
            "sonuc_metin": self.get_sonuc_display(),
            "basarili": self.sonuc == self.ONAYLANDI,
            "yontem": self.yontem,
            "kaynak": kaynak,
            "bilet": bilet,
            "tarih": timezone.localtime(self.zaman).strftime("%d.%m.%Y"),
            "kaldirma": self.kaldirma.isoformat() if self.kaldirma else None,
        }


class GirisAyari(models.Model):
    """Tek satırlık ayar: kaldırılan giriş kayıtları belirli süre sonra kendiliğinden kalıcı silinsin mi?"""

    otomatik_sil = models.BooleanField(default=False)
    sure_saat = models.PositiveSmallIntegerField(default=24)

    class Meta:
        verbose_name = "giriş kaydı ayarı"
        verbose_name_plural = "giriş kaydı ayarı"

    @classmethod
    def al(cls):
        ayar, _ = cls.objects.get_or_create(pk=1)
        return ayar

    def to_dict(self):
        return {"otomatik_sil": self.otomatik_sil, "sure_saat": self.sure_saat}
