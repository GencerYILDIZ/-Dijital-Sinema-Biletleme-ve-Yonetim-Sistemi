"""Seans tablosu (cinema_seans)."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from .film import Film
from .salon import Salon


class SeansQuerySet(models.QuerySet):
    def gelecek(self):
        return self.filter(aktif=True, baslangic__gt=timezone.now())


class Seans(models.Model):
    DUBLAJ = "dublaj"
    ALTYAZI = "altyazi"
    DILLER = [(DUBLAJ, "Türkçe Dublaj"), (ALTYAZI, "Altyazılı")]
    DIL_KISA = {DUBLAJ: "TR Dublaj", ALTYAZI: "Altyazılı"}

    film = models.ForeignKey(Film, on_delete=models.CASCADE, related_name="seanslar")
    salon = models.ForeignKey(Salon, on_delete=models.PROTECT, related_name="seanslar")
    baslangic = models.DateTimeField("başlangıç", db_index=True)
    fiyat = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    dil = models.CharField(
        "dil", max_length=10, choices=DILLER, default=DUBLAJ, db_index=True,
        help_text="Türkçe Dublaj veya Altyazılı (orijinal dil + Türkçe altyazı)",
    )
    aktif = models.BooleanField(default=True)

    objects = SeansQuerySet.as_manager()

    class Meta:
        verbose_name = "seans"
        verbose_name_plural = "seanslar"
        ordering = ["baslangic"]
        constraints = [models.UniqueConstraint(fields=["salon", "baslangic"], name="salonda_ayni_saatte_tek_seans")]

    def __str__(self):
        return f"{self.film.ad} – {self.salon.ad} – {timezone.localtime(self.baslangic):%d.%m.%Y %H:%M}"

    @property
    def bitis(self):
        return self.baslangic + timedelta(minutes=self.film.sure_dk)

    def clean(self):
        if not (self.film_id and self.salon_id and self.baslangic):
            return
        # Aynı salonda çakışan seans olmasın (temizlik için 15 dk ara bırak)
        bitis = self.baslangic + timedelta(minutes=self.film.sure_dk + 15)
        cakisan = (
            Seans.objects.filter(salon_id=self.salon_id, aktif=True)
            .exclude(pk=self.pk)
            .filter(baslangic__lt=bitis, baslangic__gte=self.baslangic - timedelta(hours=6))
            .select_related("film")
        )
        for s in cakisan:
            if s.baslangic + timedelta(minutes=s.film.sure_dk + 15) > self.baslangic:
                raise ValidationError(f"Bu salonda çakışan seans var: {s}")

    def to_dict(self):
        yerel = timezone.localtime(self.baslangic)
        return {
            "id": self.id,
            "film_id": self.film_id,
            "salon": self.salon.ad,
            "salon_id": self.salon_id,
            "baslangic": self.baslangic.isoformat(),
            "tarih": yerel.date().isoformat(),
            "saat": yerel.strftime("%H:%M"),
            "fiyat": float(self.fiyat),
            "dil": self.dil,
            "dil_metin": self.get_dil_display(),
            "dil_kisa": self.DIL_KISA.get(self.dil, ""),
        }
