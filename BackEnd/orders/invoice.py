"""
e-Arşiv görünümlü PDF fatura (ReportLab). Türkçe karakterler için projeyle gelen
DejaVu Sans fontu kullanılır (BackEnd/core/fonts).
"""
import io
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_FONT_HAZIR = False
FONT, FONT_KALIN = "Helvetica", "Helvetica-Bold"


def _fontlari_yukle():
    global _FONT_HAZIR, FONT, FONT_KALIN
    if _FONT_HAZIR:
        return
    klasor = Path(settings.BASE_DIR) / "core" / "fonts"
    try:
        pdfmetrics.registerFont(TTFont("DejaVu", str(klasor / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(klasor / "DejaVuSans-Bold.ttf")))
        for kalin in (0, 1):
            for italik in (0, 1):
                addMapping("DejaVu", kalin, italik, "DejaVu-Bold" if kalin else "DejaVu")
        FONT, FONT_KALIN = "DejaVu", "DejaVu-Bold"
    except Exception:  # noqa: BLE001 – font yoksa Helvetica ile devam
        pass
    _FONT_HAZIR = True


def _tl(deger):
    deger = Decimal(deger).quantize(Decimal("0.01"))
    tam, kurus = f"{deger:,.2f}".split(".")
    return f"{tam.replace(',', '.')},{kurus} ₺"


def _odeme_metni(siparis):
    kart = f"Kredi/Banka kartı {('•••• ' + siparis.kart_son4) if siparis.kart_son4 else ''}".strip()
    bakiye = getattr(siparis, "bakiye_tutari", 0) or 0
    if not bakiye:
        return kart
    if bakiye >= siparis.tutar:
        return f"Site bakiyesi ({_tl(bakiye)})"
    return f"Site bakiyesi {_tl(bakiye)} + {kart} {_tl(siparis.tutar - bakiye)}"


def fatura_pdf(fatura) -> bytes:
    _fontlari_yukle()
    siparis = fatura.siparis
    seans = siparis.seans
    kullanici = siparis.kullanici
    satici = settings.DUCKCINE["SATICI"]
    yerel_seans = timezone.localtime(seans.baslangic)
    yerel_tarih = timezone.localtime(fatura.tarih)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Fatura {fatura.numara}", author=satici["unvan"])
    normal = ParagraphStyle("n", fontName=FONT, fontSize=9, leading=12)
    kucuk = ParagraphStyle("k", fontName=FONT, fontSize=8, leading=10, textColor=colors.grey)
    baslik = ParagraphStyle("b", fontName=FONT_KALIN, fontSize=16, leading=20, textColor=colors.HexColor("#5b21b6"))
    kalin = ParagraphStyle("kb", parent=normal, fontName=FONT_KALIN)

    ogeler = []
    ust = Table(
        [[
            Paragraph(settings.DUCKCINE["SITE_ADI"], baslik),
            Paragraph("<b>e-ARŞİV FATURA</b>", ParagraphStyle("r", parent=kalin, fontSize=12, alignment=2)),
        ]],
        colWidths=[100 * mm, 74 * mm],
    )
    ogeler += [ust, Spacer(1, 6 * mm)]

    bilgi = Table(
        [
            [Paragraph(f"<b>SATICI</b><br/>{satici['unvan']}<br/>{satici['adres']}<br/>"
                       f"V.D.: {satici['vergi_dairesi']} – VKN: {satici['vergi_no']}", normal),
             Paragraph(f"<b>Fatura No:</b> {fatura.numara}<br/><b>Tarih:</b> {yerel_tarih:%d.%m.%Y %H:%M}<br/>"
                       f"<b>Sipariş No:</b> {siparis.siparis_no}<br/><b>Senaryo:</b> e-Arşiv / Temel", normal)],
            [Paragraph(f"<b>ALICI</b><br/>{kullanici.ad_soyad}<br/>{kullanici.email}<br/>TCKN: 11111111111", normal),
             Paragraph(f"<b>Ödeme:</b> {_odeme_metni(siparis)}"
                       f"<br/><b>İşlem No:</b> {siparis.saglayici_islem_no}", normal)],
        ],
        colWidths=[100 * mm, 74 * mm],
    )
    bilgi.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    ogeler += [bilgi, Spacer(1, 6 * mm)]

    oran = fatura.kdv_orani
    satirlar = [["#", "Açıklama", "Koltuk", "Bilet No", "KDV", "Tutar (KDV dahil)"]]
    for i, b in enumerate(siparis.biletler.select_related("koltuk").order_by("koltuk__sira", "koltuk__numara"), 1):
        satirlar.append([
            str(i),
            Paragraph(f"{seans.film.ad}<br/><font size=7>{seans.salon.ad} – {seans.get_dil_display()} – {yerel_seans:%d.%m.%Y %H:%M}</font>", normal),
            b.koltuk.kod, b.bilet_no, f"%{oran}", _tl(b.fiyat),
        ])
    tablo = Table(satirlar, colWidths=[8 * mm, 70 * mm, 16 * mm, 30 * mm, 14 * mm, 36 * mm], repeatRows=1)
    tablo.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTNAME", (0, 0), (-1, 0), FONT_KALIN),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ede9fe")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
    ]))
    ogeler += [tablo, Spacer(1, 4 * mm)]

    toplam = Table(
        [
            ["Mal/Hizmet Toplamı (Matrah)", _tl(fatura.matrah)],
            [f"Hesaplanan KDV (%{oran})", _tl(fatura.kdv_tutari)],
            ["Ödenecek Tutar", _tl(fatura.toplam)],
        ],
        colWidths=[60 * mm, 36 * mm],
        hAlign="RIGHT",
    )
    toplam.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTNAME", (0, -1), (-1, -1), FONT_KALIN),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor("#5b21b6")),
    ]))
    ogeler += [toplam, Spacer(1, 8 * mm)]

    # Salon girişi için her biletin QR kodu (kiosk okuyucusuna okutulur; QR okunmazsa bilet no yazılır)
    from .giris import qr_cizim, qr_metni

    aktif = list(siparis.biletler.filter(durum="satildi").select_related("koltuk").order_by("koltuk__sira", "koltuk__numara"))
    if aktif:
        ogeler.append(Paragraph("<b>Salon girişi</b> – Kiosktaki okuyucuya QR kodu okutun veya bilet numarasını yazın.", normal))
        ogeler.append(Spacer(1, 3 * mm))
        hucreler = [
            [qr_cizim(qr_metni(b), 30 * mm), Paragraph(f"<b>{b.bilet_no}</b><br/>Koltuk {b.koltuk.kod}", normal)]
            for b in aktif
        ]
        satirlar_qr = [sum(hucreler[i:i + 2], []) for i in range(0, len(hucreler), 2)]
        if len(satirlar_qr[-1]) < 4:
            satirlar_qr[-1] += ["", ""]
        qr_tablo = Table(satirlar_qr, colWidths=[34 * mm, 53 * mm, 34 * mm, 53 * mm])
        qr_tablo.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        ogeler += [qr_tablo, Spacer(1, 6 * mm)]
    ogeler.append(Paragraph(
        "Bu belge DuckCine akademik projesi kapsamında üretilmiş örnek bir e-Arşiv fatura görünümüdür; "
        "Gelir İdaresi Başkanlığı'na iletilmemiştir ve mali değeri yoktur.", kucuk))

    doc.build(ogeler)
    return buf.getvalue()
