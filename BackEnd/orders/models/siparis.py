"""Sipariş tablosu (orders_siparis)."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from cinema.models import Koltuk, Seans
from . import yeni_siparis_no


class Siparis(models.Model):
    BEKLEMEDE = "beklemede"
    ODENDI = "odendi"
    IPTAL = "iptal"
    SURESI_DOLDU = "suresi_doldu"
    BASARISIZ = "basarisiz"
    DURUMLAR = [
        (BEKLEMEDE, "Ödeme bekleniyor"),
        (ODENDI, "Ödendi"),
        (IPTAL, "İptal edildi"),
        (SURESI_DOLDU, "Süresi doldu"),
        (BASARISIZ, "Ödeme başarısız"),
    ]

    siparis_no = models.CharField(max_length=20, unique=True, default=yeni_siparis_no, editable=False)
    kullanici = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="siparisler")
    seans = models.ForeignKey(Seans, on_delete=models.PROTECT, related_name="siparisler")
    durum = models.CharField(max_length=15, choices=DURUMLAR, default=BEKLEMEDE, db_index=True)
    tutar = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    rezervasyon_bitis = models.DateTimeField()
    saglayici = models.CharField("ödeme sağlayıcı", max_length=20, blank=True)
    saglayici_islem_no = models.CharField("sağlayıcı işlem no", max_length=100, blank=True)
    kart_son4 = models.CharField(max_length=4, blank=True)
    kart_marka = models.CharField(max_length=20, blank=True)
    on_bilgilendirme_onay = models.BooleanField(default=False)
    mesafeli_satis_onay = models.BooleanField(default=False)
    odeme_tarihi = models.DateTimeField(null=True, blank=True)
    bakiye_tutari = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, help_text="Tutarın site bakiyesinden ödenen kısmı"
    )
    iade_tutari = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    iade_islem_no = models.CharField(max_length=100, blank=True)
    hata_mesaji = models.CharField(max_length=255, blank=True)
    olusturma = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "sipariş"
        verbose_name_plural = "siparişler"
        ordering = ["-olusturma"]

    def __str__(self):
        return self.siparis_no

    @property
    def suresi_doldu_mu(self):
        return self.durum == self.BEKLEMEDE and self.rezervasyon_bitis <= timezone.now()

    def to_dict(self):
        return {
            "siparis_no": self.siparis_no,
            "durum": self.durum,
            "durum_metin": self.get_durum_display(),
            "tutar": float(self.tutar),
            "rezervasyon_bitis": self.rezervasyon_bitis.isoformat(),
            "kalan_saniye": max(0, int((self.rezervasyon_bitis - timezone.now()).total_seconds()))
            if self.durum == self.BEKLEMEDE
            else 0,
            "koltuklar": [b.koltuk.kod for b in self.biletler.select_related("koltuk").order_by("koltuk__sira", "koltuk__numara")],
            "seans": self.seans.to_dict(),
            "film": self.seans.film.ad,
        }
