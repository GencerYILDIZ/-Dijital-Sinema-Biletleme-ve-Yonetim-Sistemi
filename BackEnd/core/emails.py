"""
Tüm e-postalar buradan gider. Her işlemin kendi e-postası ve şablonu vardır:

  dogrulama_kodu   → Üye olurken e-posta adresini doğrulama kodu
  giris_kodu       → 2 adımlı doğrulama (2FA) giriş kodu
  sifre_sifirlama  → "Şifremi unuttum" sıfırlama bağlantısı
  sifre_degisti    → Şifre değiştirildi / sıfırlandı güvenlik bildirimi
  iki_fa_durum     → 2 adımlı doğrulama açıldı / kapatıldı bildirimi
  hos_geldin       → Doğrulama sonrası karşılama
  bilet_onayi      → Bilet + PDF fatura eki
  bilet_iptal      → İptal ve iade bildirimi

E-postalar .env'deki SMTP hesabından (gönderen) kullanıcının KENDİ adresine (alıcı)
gider; yani siteye kim hangi adresle kayıt olursa olsun kod o adrese ulaşır.
SMTP ayarlı değilse e-postalar runserver terminaline yazılır.

Her fonksiyon gönderim başarılıysa True, değilse False döndürür; hata işlemi bozmaz.
"""
import logging
import re

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

logger = logging.getLogger("duckcine")


# ------------------------------------------------------------------ yardımcılar
def _cihaz(request):
    """User-Agent'tan okunabilir kısa cihaz bilgisi: 'Chrome · Windows'."""
    if request is None:
        return ""
    ua = request.META.get("HTTP_USER_AGENT", "")
    tarayici = next(
        (ad for desen, ad in [(r"Edg/", "Edge"), (r"OPR/|Opera", "Opera"), (r"Firefox/", "Firefox"),
                              (r"Chrome/", "Chrome"), (r"Safari/", "Safari")] if re.search(desen, ua)),
        "Bilinmeyen tarayıcı",
    )
    sistem = next(
        (ad for desen, ad in [(r"Windows", "Windows"), (r"Android", "Android"), (r"iPhone|iPad", "iOS"),
                              (r"Mac OS X", "macOS"), (r"Linux", "Linux")] if re.search(desen, ua)),
        "",
    )
    return f"{tarayici} · {sistem}" if sistem else tarayici


def _guvenlik(request):
    """Güvenlik e-postalarında gösterilen 'ne zaman, nereden' bilgisi."""
    from core.api import istemci_ip

    return {
        "zaman": timezone.localtime(),
        "ip": istemci_ip(request) if request is not None else "",
        "cihaz": _cihaz(request),
    }


# Gerçek olmayan (demo/test) alan adları: bu adreslere SMTP ile gönderilirse Gmail
# "Adres bulunamadı" iade postası döner. Bu yüzden gönderilmez, sadece terminale yazılır.
SAHTE_ALANLAR = (".local", ".test", ".example", ".invalid", ".localhost")


def gercek_adres_mi(alici):
    alan = (alici or "").rsplit("@", 1)[-1].strip().lower()
    return bool(alan) and "." in alan and not alan.endswith(SAHTE_ALANLAR)


def _gonder(alici, konu, sablon, baglam, ekler=None):
    if not gercek_adres_mi(alici):
        logger.warning("E-posta gönderilmedi (gerçek olmayan adres): %s -> %s", sablon, alici)
        return False
    site = settings.DUCKCINE["SITE_ADI"]
    baglam = {**baglam, "site_adi": site, "site_url": settings.DUCKCINE["SITE_URL"], "konu": konu}
    try:
        metin = render_to_string(f"emails/{sablon}.txt", baglam)
        html = render_to_string(f"emails/{sablon}.html", baglam)
        mesaj = EmailMultiAlternatives(f"{site} | {konu}", metin, settings.DEFAULT_FROM_EMAIL, [alici])
        mesaj.attach_alternative(html, "text/html")
        for ad, icerik, tip in ekler or []:
            mesaj.attach(ad, icerik, tip)
        mesaj.send(fail_silently=False)
        logger.info("E-posta gönderildi: %s -> %s", sablon, alici)
        return True
    except Exception:  # noqa: BLE001
        logger.exception("E-posta gönderilemedi: %s -> %s", sablon, alici)
        return False


def _dakika():
    return int(settings.DUCKCINE["DOGRULAMA_KODU_SURESI"].total_seconds() // 60)


# ------------------------------------------------------------------ üyelik
def dogrulama_kodu(kullanici, kod, request=None):
    return _gonder(
        kullanici.email,
        f"E-posta doğrulama kodunuz: {kod}",
        "dogrulama",
        {"kullanici": kullanici, "kod": kod, "dakika": _dakika(), **_guvenlik(request)},
    )


def giris_kodu(kullanici, kod, request=None):
    return _gonder(
        kullanici.email,
        f"Giriş doğrulama kodunuz: {kod}",
        "giris_kodu",
        {"kullanici": kullanici, "kod": kod, "dakika": _dakika(), **_guvenlik(request)},
    )


def sifre_sifirlama(kullanici, link, request=None):
    return _gonder(
        kullanici.email,
        "Şifre sıfırlama isteği",
        "sifre_sifirla",
        {"kullanici": kullanici, "link": link, "saat": settings.PASSWORD_RESET_TIMEOUT // 3600, **_guvenlik(request)},
    )


def sifre_degisti(kullanici, request=None, sifirlama=False):
    return _gonder(
        kullanici.email,
        "Şifreniz sıfırlandı" if sifirlama else "Şifreniz değiştirildi",
        "sifre_degisti",
        {"kullanici": kullanici, "sifirlama": sifirlama, **_guvenlik(request)},
    )


def iki_fa_onay_kodu(kullanici, kod, request=None):
    return _gonder(
        kullanici.email,
        f"İki adımlı doğrulamayı açma kodunuz: {kod}",
        "iki_fa_onay",
        {"kullanici": kullanici, "kod": kod, "dakika": _dakika(), **_guvenlik(request)},
    )


def iki_fa_durum(kullanici, aktif, request=None):
    return _gonder(
        kullanici.email,
        "İki adımlı doğrulama açıldı" if aktif else "İki adımlı doğrulama kapatıldı",
        "iki_fa_durum",
        {"kullanici": kullanici, "aktif": aktif, **_guvenlik(request)},
    )


def hos_geldin(kullanici):
    return _gonder(kullanici.email, "Aramıza hoş geldin!", "hos_geldin", {"kullanici": kullanici})


# ------------------------------------------------------------------ biletler
def bilet_onayi(siparis, pdf_bytes=None):
    biletler = list(siparis.biletler.select_related("koltuk").order_by("koltuk__sira", "koltuk__numara"))
    ekler = []
    # E-bilet: siparişin bütün koltuklarının giriş QR kodları tek PDF'te
    ebilet_var = False
    try:
        from orders.ebilet import ebilet_pdf

        ekler.append((f"e-bilet-{siparis.siparis_no}.pdf", ebilet_pdf(siparis), "application/pdf"))
        ebilet_var = True
    except Exception:  # noqa: BLE001 – e-bilet üretilemese de onay e-postası gider
        logger.exception("E-bilet üretilemedi: %s", siparis.siparis_no)
    if pdf_bytes:
        ekler.append((f"fatura-{siparis.fatura.numara}.pdf", pdf_bytes, "application/pdf"))
    return _gonder(
        siparis.kullanici.email,
        f"Biletiniz hazır – {siparis.seans.film.ad}",
        "bilet",
        {
            "kullanici": siparis.kullanici,
            "siparis": siparis,
            "seans": siparis.seans,
            "baslangic": timezone.localtime(siparis.seans.baslangic),
            "biletler": biletler,
            "fatura_var": bool(pdf_bytes),
            "ebilet_var": ebilet_var,
        },
        ekler,
    )


def bilet_iptal(bilet, iade_tutari, bakiye=None):
    """İptal bildirimi: ücret site bakiyesine eklendi, karta/bankaya iade yapılmaz."""
    return _gonder(
        bilet.kullanici.email,
        "Biletiniz iptal edildi",
        "iptal",
        {
            "kullanici": bilet.kullanici,
            "bilet": bilet,
            "baslangic": timezone.localtime(bilet.seans.baslangic),
            "iade_tutari": iade_tutari,
            "bakiye": bakiye,
        },
    )


# ------------------------------------------------------------------ destek
def destek_yaniti(talep, yanit):
    """Destek ekibi bir talebi yanıtlayınca kullanıcıya (veya misafirin e-postasına) gönderilir."""
    return _gonder(
        talep.email,
        f"Destek talebiniz yanıtlandı ({talep.talep_no})",
        "destek_yaniti",
        {"talep": talep, "yanit": yanit, "ad": (talep.ad or "").split(" ")[0], "uye": bool(talep.kullanici_id)},
    )
