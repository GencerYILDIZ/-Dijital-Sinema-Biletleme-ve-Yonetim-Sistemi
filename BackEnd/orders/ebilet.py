"""
E-bilet PDF'i: bir siparişin bütün koltukları tek belgede, her koltuğun kendi giriş QR koduyla.
4 koltuk alan kullanıcı tek sayfada 4 QR görür; sayfa başına 6 bilet sığar, fazlası sonraki sayfaya geçer.
Onay e-postasına faturayla birlikte eklenir ve Biletlerim'den tekrar indirilebilir.
"""
import io

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MOR = colors.HexColor("#5b21b6")
MOR_ACIK = colors.HexColor("#ede9fe")
GRI = colors.HexColor("#6b7280")
CIZGI = colors.HexColor("#c4b5fd")


def _qr(metin, boyut):
    w = QrCodeWidget(metin, barLevel="M")
    x1, y1, x2, y2 = w.getBounds()
    d = Drawing(boyut, boyut, transform=[boyut / (x2 - x1), 0, 0, boyut / (y2 - y1), 0, 0])
    d.add(w)
    return d


def ebilet_pdf_olustur(veri, font="Helvetica", font_kalin="Helvetica-Bold"):
    """
    veri = {site, film, tarih, saat, salon, dil, siparis_no, kisi, giris_once_dk,
            biletler: [{bilet_no, koltuk, qr (metin) veya None, kullanildi}]}
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=14 * mm, title=f"E-bilet {veri['siparis_no']}", author=veri["site"])
    st = lambda ad, **k: ParagraphStyle(ad, fontName=k.pop("fn", font), **k)  # noqa: E731
    marka = st("m", fn=font_kalin, fontSize=20, leading=24, textColor=MOR)
    sag = st("s", fn=font_kalin, fontSize=13, leading=16, alignment=2, textColor=MOR)
    film = st("f", fn=font_kalin, fontSize=17, leading=21)
    bilgi = st("b", fontSize=10, leading=14)
    kucuk = st("k", fontSize=8, leading=10, textColor=GRI)
    koltuk = st("ko", fn=font_kalin, fontSize=22, leading=26, alignment=1)
    no = st("no", fn=font_kalin, fontSize=11, leading=14, alignment=1, textColor=MOR)
    alt = st("a", fontSize=8, leading=10, alignment=1, textColor=GRI)
    kullanildi = st("ku", fn=font_kalin, fontSize=13, leading=16, alignment=1, textColor=GRI)

    ogeler = []
    ust = Table([[Paragraph(veri["site"], marka), Paragraph("E-BİLET", sag)]], colWidths=[110 * mm, 68 * mm])
    ust.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, 0), 1.2, MOR),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    ogeler += [ust, Spacer(1, 5 * mm)]

    adet = len(veri["biletler"])
    ozet = Table(
        [
            [Paragraph(veri["film"], film), ""],
            [Paragraph(f"<b>Tarih:</b> {veri['tarih']}  ·  <b>Seans:</b> {veri['saat']}", bilgi),
             Paragraph(f"<b>Salon:</b> {veri['salon']}  ·  <b>Dil:</b> {veri['dil']}", bilgi)],
            [Paragraph(f"<b>Sipariş No:</b> {veri['siparis_no']}", bilgi),
             Paragraph(f"<b>Ad Soyad:</b> {veri['kisi']}  ·  <b>{adet} bilet</b>", bilgi)],
        ],
        colWidths=[89 * mm, 89 * mm],
    )
    ozet.setStyle(TableStyle([
        ("SPAN", (0, 0), (1, 0)),
        ("BACKGROUND", (0, 0), (-1, -1), MOR_ACIK),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    ogeler += [ozet, Spacer(1, 4 * mm)]
    ogeler.append(Paragraph(
        f"<b>Salona giriş:</b> Kiosktaki okuyucuya ya da kameraya koltuğunuzun QR kodunu okutun. "
        f"Her koltuğun kodu ayrıdır ve bir kez kullanılır. Girişler seanstan {veri['giris_once_dk']} dakika önce açılır. "
        f"QR okunmazsa altındaki bilet numarasını kioska yazabilirsiniz.", bilgi))
    ogeler.append(Spacer(1, 5 * mm))

    qr_boyut = 52 * mm
    kartlar = []
    for i, b in enumerate(veri["biletler"], 1):
        ust_hucre = _qr(b["qr"], qr_boyut) if b.get("qr") and not b.get("kullanildi") else Paragraph("KULLANILDI", kullanildi)
        kart = Table(
            [[ust_hucre], [Paragraph(f"Koltuk {b['koltuk']}", koltuk)], [Paragraph(b["bilet_no"], no)],
             [Paragraph(f"Bilet {i} / {adet}  ·  {veri['saat']}  ·  {veri['salon']}", alt)]],
            colWidths=[80 * mm], rowHeights=[qr_boyut + 4 * mm, None, None, None],
        )
        kart.setStyle(TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOX", (0, 0), (-1, -1), 1, CIZGI),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, CIZGI, None, (2, 2)),
            ("TOPPADDING", (0, 0), (-1, 0), 6), ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
        ]))
        kartlar.append(kart)
    if len(kartlar) % 2:
        kartlar.append("")
    for i in range(0, len(kartlar), 2):
        satir = Table([kartlar[i:i + 2]], colWidths=[89 * mm, 89 * mm])
        satir.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
        ogeler += [KeepTogether([satir, Spacer(1, 5 * mm)])]

    ogeler.append(Paragraph(
        "Bu e-bilet DuckCine akademik projesi kapsamında üretilmiştir. QR kodları kişiye özeldir; paylaşmayın. "
        "Ekran görüntüsü yerine bu belgeyi ya da Biletlerim sayfasını kullanmanız önerilir.", kucuk))
    doc.build(ogeler)
    return buf.getvalue()


def ebilet_pdf(siparis):
    """Siparişin satılmış biletleri için e-bilet PDF'i (iptal edilenler yer almaz)."""
    from django.conf import settings
    from django.utils import timezone

    from . import invoice
    from .giris import GIRIS_ONCE_DK, qr_metni
    from .models import Bilet

    invoice._fontlari_yukle()
    seans = siparis.seans
    yerel = timezone.localtime(seans.baslangic)
    biletler = (siparis.biletler.filter(durum=Bilet.SATILDI).select_related("koltuk")
                .order_by("koltuk__sira", "koltuk__numara"))
    veri = {
        "site": settings.DUCKCINE["SITE_ADI"],
        "film": seans.film.ad,
        "tarih": yerel.strftime("%d.%m.%Y"),
        "saat": yerel.strftime("%H:%M"),
        "salon": seans.salon.ad,
        "dil": seans.get_dil_display(),
        "siparis_no": siparis.siparis_no,
        "kisi": siparis.kullanici.ad_soyad or siparis.kullanici.username,
        "giris_once_dk": GIRIS_ONCE_DK,
        "biletler": [
            {"bilet_no": b.bilet_no, "koltuk": b.koltuk.kod, "qr": qr_metni(b), "kullanildi": b.giris_zamani is not None}
            for b in biletler
        ],
    }
    return ebilet_pdf_olustur(veri, invoice.FONT, invoice.FONT_KALIN)
