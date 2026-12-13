"""Film tablosu (cinema_film)."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils.text import slugify

from core import dil
from . import youtube_adresi, youtube_dogrula
from .etiket import Etiket
from .tur import Tur


class Film(models.Model):
    VIZYONDA = "vizyon"
    YAKINDA = "yakinda"
    ARSIV = "arsiv"
    DURUMLAR = [(VIZYONDA, "Vizyonda"), (YAKINDA, "Yakında"), (ARSIV, "Arşiv")]

    YAS_SINIRLARI = [(0, "Genel İzleyici"), (7, "7+"), (13, "13+"), (16, "16+"), (18, "18+")]

    ad = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True, blank=True)
    orijinal_ad = models.CharField(max_length=150, blank=True)
    turler = models.ManyToManyField(Tur, related_name="filmler", verbose_name="türler")
    sure_dk = models.PositiveSmallIntegerField("süre (dk)", validators=[MinValueValidator(1)])
    konu = models.TextField(blank=True)
    konu_en = models.TextField("konu (İngilizce)", blank=True, help_text="Site İngilizce açıldığında gösterilir; boşsa Türkçe konu gösterilir.")
    yonetmen = models.CharField(max_length=120, blank=True)
    oyuncular = models.CharField(max_length=400, blank=True, help_text="Virgülle ayırın")
    puan = models.DecimalField(
        max_digits=3, decimal_places=1, default=0, validators=[MinValueValidator(0), MaxValueValidator(10)]
    )
    yas_siniri = models.PositiveSmallIntegerField("yaş sınırı", choices=YAS_SINIRLARI, default=0)
    vizyon_durumu = models.CharField(max_length=10, choices=DURUMLAR, default=VIZYONDA, db_index=True)
    vizyon_tarihi = models.DateField(null=True, blank=True)
    afis = models.FileField(upload_to="afisler/", blank=True)
    afis_url = models.URLField("afiş adresi", blank=True, help_text="Dosya yüklenmezse bu adres kullanılır")
    fragman_url = models.URLField(
        "YouTube fragman bağlantısı", blank=True, validators=[youtube_dogrula],
        help_text="Örn. https://www.youtube.com/watch?v=... – sitede Fragman butonu bu adrese yönlendirir.",
    )
    etiketler = models.ManyToManyField(Etiket, blank=True, related_name="filmler", verbose_name="öneri etiketleri")
    # Filmin desteklediği gösterim dilleri (yönetici film formundaki onay kutularından seçer).
    # Seans sadece filmin desteklediği dilde açılabilir; müşteri film kartında bunları görür.
    dublaj = models.BooleanField("Türkçe dublaj", default=True)
    altyazi = models.BooleanField("altyazılı", default=False, help_text="Orijinal dil + Türkçe altyazı")
    olusturma = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "film"
        verbose_name_plural = "filmler"
        ordering = ["-vizyon_tarihi", "ad"]

    def __str__(self):
        return self.ad

    def save(self, *args, **kwargs):
        if not self.slug:
            taban = slugify(self.ad.replace("ı", "i")) or "film"
            slug, i = taban, 2
            while Film.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, i = f"{taban}-{i}", i + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def afis_adresi(self):
        if self.afis:
            return self.afis.url
        return self.afis_url

    def to_dict(self, detay=False):
        d = {
            "id": self.id,
            "ad": self.ad,
            "slug": self.slug,
            "turler": [dil.tur_adi(t.ad) for t in self.turler.all()],
            "sure_dk": self.sure_dk,
            "puan": float(self.puan),
            "yas_siniri": self.yas_siniri,
            "yas_siniri_metin": self.get_yas_siniri_display(),
            "vizyon_durumu": self.vizyon_durumu,
            "vizyon_tarihi": self.vizyon_tarihi.isoformat() if self.vizyon_tarihi else None,
            "afis": self.afis_adresi(),
            "fragman_url": youtube_adresi(self.fragman_url) or "",
            "dublaj": self.dublaj,
            "altyazi": self.altyazi,
        }
        if detay:
            d.update(
                {
                    "orijinal_ad": self.orijinal_ad,
                    "konu": (self.konu_en or self.konu) if dil.ingilizce_mi() else self.konu,
                    "yonetmen": self.yonetmen,
                    "oyuncular": [o.strip() for o in self.oyuncular.split(",") if o.strip()],
                }
            )
        return d
