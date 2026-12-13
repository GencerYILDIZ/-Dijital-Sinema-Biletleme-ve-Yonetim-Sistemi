"""Bilet tablosu (orders_bilet)."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from cinema.models import Koltuk, Seans
from . import yeni_bilet_no
from .siparis import Siparis


class BiletQuerySet(models.QuerySet):
    def dolu(self):
        """Koltuğu meşgul eden biletler: satılmış veya süresi dolmamış rezervasyon."""
        return self.filter(
            Q(durum=Bilet.SATILDI) | Q(durum=Bilet.REZERVE, rezervasyon_bitis__gt=timezone.now())
        )


class Bilet(models.Model):
    REZERVE = "rezerve"
    SATILDI = "satildi"
    IPTAL = "iptal"
    SURESI_DOLDU = "suresi_doldu"
    DURUMLAR = [(REZERVE, "Rezerve"), (SATILDI, "Satıldı"), (IPTAL, "İptal"), (SURESI_DOLDU, "Süresi doldu")]
    AKTIF_DURUMLAR = (REZERVE, SATILDI)

    bilet_no = models.CharField(max_length=20, unique=True, default=yeni_bilet_no, editable=False)
    siparis = models.ForeignKey(Siparis, on_delete=models.CASCADE, related_name="biletler")
    kullanici = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="biletler")
    seans = models.ForeignKey(Seans, on_delete=models.PROTECT, related_name="biletler")
    koltuk = models.ForeignKey(Koltuk, on_delete=models.PROTECT, related_name="biletler")
    fiyat = models.DecimalField(max_digits=8, decimal_places=2)
    durum = models.CharField(max_length=15, choices=DURUMLAR, default=REZERVE, db_index=True)
    rezervasyon_bitis = models.DateTimeField()
    gizlendi = models.BooleanField(default=False, help_text="Kullanıcı geçmişinden sildi")
    iptal_tarihi = models.DateTimeField(null=True, blank=True)
    giris_zamani = models.DateTimeField(
        null=True, blank=True, help_text="Salon girişinde (kiosk veya görevli) onaylandığı an; bilet bir kez kullanılır"
    )
    olusturma = models.DateTimeField(auto_now_add=True)

    objects = BiletQuerySet.as_manager()

    class Meta:
        verbose_name = "bilet"
        verbose_name_plural = "biletler"
        ordering = ["-olusturma"]
        constraints = [
            # Çift satışa karşı veritabanı seviyesinde son savunma hattı:
            # aynı seansta aynı koltuk için en fazla bir "rezerve/satıldı" bilet olabilir.
            models.UniqueConstraint(
                fields=["seans", "koltuk"],
                condition=Q(durum__in=["rezerve", "satildi"]),
                name="seans_koltuk_tek_aktif_bilet",
            )
        ]

    def __str__(self):
        return f"{self.bilet_no} ({self.koltuk.kod})"

    def iptal_edilebilir_mi(self):
        if self.durum != self.SATILDI or self.giris_zamani is not None:
            return False
        son = self.seans.baslangic - timezone.timedelta(hours=settings.DUCKCINE["IPTAL_SON_SAAT"])
        return timezone.now() < son

    def to_dict(self):
        s = self.seans
        yerel = timezone.localtime(s.baslangic)
        return {
            "id": self.id,
            "bilet_no": self.bilet_no,
            "siparis_no": self.siparis.siparis_no,
            "durum": self.durum,
            "durum_metin": self.get_durum_display(),
            "film": s.film.ad,
            "film_id": s.film_id,
            "afis": s.film.afis_adresi(),
            "salon": s.salon.ad,
            "dil": s.dil,
            "dil_metin": s.get_dil_display(),
            "koltuk": self.koltuk.kod,
            "baslangic": s.baslangic.isoformat(),
            "tarih": yerel.strftime("%d.%m.%Y"),
            "saat": yerel.strftime("%H:%M"),
            "fiyat": float(self.fiyat),
            "iptal_edilebilir": self.iptal_edilebilir_mi(),
            "fatura_var": hasattr(self.siparis, "fatura"),
            "kullanildi": self.giris_zamani is not None,
            "giris_saati": timezone.localtime(self.giris_zamani).strftime("%d.%m.%Y %H:%M") if self.giris_zamani else None,
        }
