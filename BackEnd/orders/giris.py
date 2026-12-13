"""
Salon girişi: bilet doğrulama (kiosk + görevli), bilet QR kodu.

Bilet şu iki yoldan biriyle okutulur; ikisi de aynı kutudan girilir:
  * QR kod:  "DCQ1:DC-XXXXXXXX:<imza>"  – imza sunucunun gizli anahtarıyla (HMAC-SHA256) atılır,
             uydurma QR'lar reddedilir. İmza 16 harflik büyük harf/rakamdır; böylece QR seyrek
             ve kolay okunur (25×25). QR içeriği asla bağlantı olarak açılmaz, sadece metindir.
  * Elle:    "DC-XXXXXXXX" (büyük/küçük harf, boşluk, tire önemsiz)

Bir bilet sadece bir kez kullanılır; aynı anda iki okutmada satır kilidi sayesinde
yalnızca ilki geçer. Her deneme GirisKaydi tablosuna yazılır (admin canlı akışı buradan gelir).
"""
import base64
import re
from datetime import timedelta

from django.core import signing
from django.utils.crypto import constant_time_compare, salted_hmac
from django.db import transaction
from django.utils import timezone

from .models import Bilet, GirisKaydi

GIRIS_ONCE_DK = 30          # girişler seans başlamadan bu kadar dakika önce açılır
QR_ON_EK = "DCQ1"
_imzaci = signing.Signer(salt="duckcine.bilet-qr")   # eski (uzun) QR'lar için
_IMZA_TUZ = "duckcine.bilet-qr.v2"
_BILET_NO = re.compile(r"^DC-[A-Z0-9]{8}$")

MESAJLAR = {
    GirisKaydi.ONAYLANDI: "Biletiniz onaylandı. İyi seyirler!",
    GirisKaydi.KULLANILMIS: "Bu bilet daha önce kullanıldı.",
    GirisKaydi.IPTAL: "Bu bilet iptal edilmiş.",
    GirisKaydi.ODENMEMIS: "Bu biletin ödemesi tamamlanmamış.",
    GirisKaydi.ERKEN: f"Bu seansın girişi, seanstan {GIRIS_ONCE_DK} dakika önce açılır.",
    GirisKaydi.GEC: "Bu seans sona erdi.",
    GirisKaydi.BULUNAMADI: "Bilet bulunamadı. Numarayı kontrol edip tekrar deneyin.",
    GirisKaydi.GECERSIZ_QR: "QR kod geçersiz. Bilet numaranızı elle yazabilirsiniz.",
}


# ------------------------------------------------------------------ QR
def _imza(bilet_no):
    ozet = salted_hmac(_IMZA_TUZ, bilet_no, algorithm="sha256").digest()
    return base64.b32encode(ozet).decode("ascii")[:16]      # A-Z ve 2-7: QR'da en seyrek kodlama


def qr_metni(bilet):
    """Bilete basılacak QR'ın içeriği (imzalı, kısa)."""
    return f"{QR_ON_EK}:{bilet.bilet_no}:{_imza(bilet.bilet_no)}"


def qr_svg(metin, boyut=220):
    """QR kodu SVG olarak üretir (ReportLab; ek paket gerekmez)."""
    from reportlab.graphics import renderSVG
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing

    w = QrCodeWidget(metin, barLevel="M")
    x1, y1, x2, y2 = w.getBounds()
    d = Drawing(boyut, boyut, transform=[boyut / (x2 - x1), 0, 0, boyut / (y2 - y1), 0, 0])
    d.add(w)
    return renderSVG.drawToString(d)


def qr_cizim(metin, boyut):
    """PDF içine konacak QR çizimi (ReportLab Drawing)."""
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing

    w = QrCodeWidget(metin, barLevel="M")
    x1, y1, x2, y2 = w.getBounds()
    d = Drawing(boyut, boyut, transform=[boyut / (x2 - x1), 0, 0, boyut / (y2 - y1), 0, 0])
    d.add(w)
    return d


# ------------------------------------------------------------------ çözümleme
def kodu_coz(metin):
    """
    Okutulan/yazılan metinden bilet numarasını çıkarır.
    (bilet_no, None) veya (None, hata_sonucu) döndürür.
    """
    ham = (metin or "").strip()
    if not ham:
        return None, GirisKaydi.BULUNAMADI
    if ham.upper().startswith(QR_ON_EK + ":"):
        parca = ham.split(":")
        if len(parca) == 3 and len(parca[2]) == 16:
            bilet_no = parca[1].upper()
            if _BILET_NO.match(bilet_no) and constant_time_compare(parca[2].upper(), _imza(bilet_no)):
                return bilet_no, None
            return None, GirisKaydi.GECERSIZ_QR
        try:                                        # önceki sürümün uzun QR'ları
            deger = _imzaci.unsign(ham)
        except signing.BadSignature:
            return None, GirisKaydi.GECERSIZ_QR
        return deger.split(":", 1)[1], None
    # Elle giriş: boşluk/tire/büyük-küçük harf önemsiz; "DC" ön eki yazılmasa da olur
    duz = re.sub(r"[\s\-_]", "", ham.replace("İ", "I").replace("ı", "I").upper())
    if len(duz) == 10 and duz.startswith("DC"):     # "DC" yazılmış; 8 karakterlik kodun kendisi de DC ile başlayabilir
        duz = duz[2:]
    aday = "DC-" + duz
    if not _BILET_NO.match(aday):
        return None, GirisKaydi.BULUNAMADI
    return aday, None


def _bilet_durumu(bilet, simdi):
    if bilet.durum == Bilet.IPTAL:
        return GirisKaydi.IPTAL
    if bilet.durum != Bilet.SATILDI:
        return GirisKaydi.ODENMEMIS
    if bilet.giris_zamani is not None:
        return GirisKaydi.KULLANILMIS
    seans = bilet.seans
    if simdi < seans.baslangic - timedelta(minutes=GIRIS_ONCE_DK):
        return GirisKaydi.ERKEN
    if simdi > seans.bitis:
        return GirisKaydi.GEC
    return GirisKaydi.ONAYLANDI


def bilet_bilgisi(bilet, kisi_goster=False):
    """Ekranda gösterilecek bilet özeti. Kiosk'ta kişi adı gösterilmez."""
    s = bilet.seans
    yerel = timezone.localtime(s.baslangic)
    veri = {
        "bilet_no": bilet.bilet_no,
        "film": s.film.ad,
        "afis": s.film.afis_adresi(),
        "salon": s.salon.ad,
        "dil": s.get_dil_display(),
        "tarih": yerel.strftime("%d.%m.%Y"),
        "saat": yerel.strftime("%H:%M"),
        "koltuk": bilet.koltuk.kod,
    }
    if bilet.giris_zamani:
        veri["giris_saati"] = timezone.localtime(bilet.giris_zamani).strftime("%H:%M")
    if kisi_goster:
        veri["kisi"] = bilet.kullanici.ad_soyad or bilet.kullanici.username
        veri["email"] = bilet.kullanici.email
    return veri


# ------------------------------------------------------------------ doğrulama
def dogrula(metin, *, yontem, kiosk=None, gorevli=None, onayla=True):
    """
    Bileti doğrular; onayla=True ise geçerli bileti "kullanıldı" yapar ve denemeyi kaydeder.
    onayla=False (görevlinin "sadece sorgula"sı) hiçbir şeyi değiştirmez.
    Sözlük döndürür: {sonuc, basarili, mesaj, bilet?}
    """
    bilet_no, sonuc = kodu_coz(metin)
    girilen = (bilet_no or (metin or "").strip())[:40]
    if sonuc == GirisKaydi.GECERSIZ_QR:
        girilen = "QR (geçersiz)"
    bilet = None
    simdi = timezone.now()

    with transaction.atomic():
        if bilet_no:
            # Sadece bilet satırı kilitlenir: aynı bilet iki kioskta aynı anda okutulursa biri bekler
            bilet = Bilet.objects.select_for_update(of=("self",)).filter(bilet_no=bilet_no).select_related(
                "seans__film", "seans__salon", "koltuk", "kullanici"
            ).first()
            sonuc = _bilet_durumu(bilet, simdi) if bilet else GirisKaydi.BULUNAMADI

        if onayla:
            if sonuc == GirisKaydi.ONAYLANDI:
                bilet.giris_zamani = simdi
                bilet.save(update_fields=["giris_zamani"])
            GirisKaydi.objects.create(
                zaman=simdi, bilet=bilet, girilen=girilen, sonuc=sonuc, yontem=yontem, kiosk=kiosk, gorevli=gorevli
            )

    mesaj = MESAJLAR[sonuc]
    if sonuc == GirisKaydi.KULLANILMIS and bilet.giris_zamani:
        giris = timezone.localtime(bilet.giris_zamani)
        bicim = "%H:%M" if giris.date() == timezone.localtime(simdi).date() else "%d.%m.%Y %H:%M"
        mesaj = f"Bu bilet daha önce kullanıldı (giriş: {giris.strftime(bicim)})."
    elif sonuc == GirisKaydi.ONAYLANDI and not onayla:
        mesaj = "Bilet geçerli. Girişi onaylamak için 'Girişi onayla'ya basın."

    sonuc_veri = {"sonuc": sonuc, "basarili": sonuc == GirisKaydi.ONAYLANDI, "mesaj": mesaj}
    if bilet is not None:
        sonuc_veri["bilet"] = bilet_bilgisi(bilet, kisi_goster=(yontem == GirisKaydi.GOREVLI))
    return sonuc_veri
