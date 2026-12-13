"""Sıkça sorulan sorular tablosu (support_sss)."""

from django.db import models


class SSS(models.Model):
    """Destek botunun tek bilgi kaynağı. Bot sadece buradaki onaylı cevabı anlatır."""

    KATEGORILER = [
        ("odeme", "Ödeme"),
        ("iptal", "İptal ve iade"),
        ("fatura", "Fatura"),
        ("bilet", "Bilet ve koltuk"),
        ("hesap", "Hesap ve güvenlik"),
        ("genel", "Genel"),
    ]

    soru = models.CharField(max_length=200)
    cevap = models.TextField(help_text="Onaylı cevap. Ollama kapalıysa aynen gösterilir.")
    kategori = models.CharField(max_length=10, choices=KATEGORILER, default="genel")
    sira = models.PositiveSmallIntegerField(default=0)
    aktif = models.BooleanField(default=True)
    kisisel_bilgi = models.BooleanField(
        "kişisel bilgi ekle",
        default=False,
        help_text="İşaretliyse giriş yapan kullanıcının yaklaşan biletleri bota bağlam olarak verilir.",
    )
    ilgili = models.ManyToManyField("self", blank=True, symmetrical=False, verbose_name="ilgili sorular")

    class Meta:
        verbose_name = "SSS"
        verbose_name_plural = "SSS"
        ordering = ["sira", "id"]

    def __str__(self):
        return self.soru

    def to_dict(self):
        return {"id": self.id, "soru": self.soru, "kategori": self.kategori}
