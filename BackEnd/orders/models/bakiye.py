"""Site bakiyesi hareketleri (orders_bakiyehareketi). Bakiye = kullanıcının hareketlerinin toplamı."""

from django.conf import settings
from django.db import models


class BakiyeHareketi(models.Model):
    IADE = "iade"
    ODEME = "odeme"
    DUZELTME = "duzeltme"
    TURLER = [(IADE, "Bilet iadesi"), (ODEME, "Bilet ödemesi"), (DUZELTME, "Düzeltme")]

    kullanici = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bakiye_hareketleri")
    tutar = models.DecimalField(max_digits=10, decimal_places=2, help_text="+ bakiyeye eklenen, − bakiyeden harcanan")
    tur = models.CharField(max_length=10, choices=TURLER)
    aciklama = models.CharField(max_length=200, blank=True)
    siparis = models.ForeignKey("orders.Siparis", on_delete=models.SET_NULL, null=True, blank=True, related_name="bakiye_hareketleri")
    bilet = models.ForeignKey("orders.Bilet", on_delete=models.SET_NULL, null=True, blank=True, related_name="bakiye_hareketleri")
    olusturma = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "bakiye hareketi"
        verbose_name_plural = "bakiye hareketleri"
        ordering = ["-olusturma", "-id"]

    def __str__(self):
        return f"{self.kullanici} {self.tutar} ({self.get_tur_display()})"

    def to_dict(self):
        return {
            "id": self.id,
            "tutar": float(self.tutar),
            "tur": self.tur,
            "tur_metin": self.get_tur_display(),
            "aciklama": self.aciklama,
            "tarih": self.olusturma.isoformat(),
        }
