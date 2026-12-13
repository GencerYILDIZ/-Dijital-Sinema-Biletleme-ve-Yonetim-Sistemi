"""
Ödeme sağlayıcı katmanı.

Kart numarası ve CVV bizim veritabanımıza HİÇ yazılmaz. Gerçek sağlayıcıda (iyzico,
Stripe) kart bilgisi sağlayıcının formuna/JS kütüphanesine girilir ve sunucumuza
sadece tek kullanımlık bir token gelir. Burada aynı akış "sandbox" sağlayıcısıyla
taklit edilir:

  1) Ön yüz kart bilgilerini /api/odeme/sandbox/kart-token/ ucuna yollar
     (gerçekte bu adım sağlayıcının JS'i olur) → tek kullanımlık `kart_token` alır.
  2) /api/odeme/ ucuna sadece bu token gider.
  3) "Kartı kaydet" seçiliyse sağlayıcı kalıcı bir kart token'ı döner; biz
     sadece token + son 4 hane + son kullanma + marka saklarız.

Gerçek sağlayıcıya geçmek için OdemeSaglayici arayüzünü uygulayan bir sınıf yazıp
saglayici_getir() içine eklemek yeterli.

SİMÜLASYON: Hiçbir yere para gönderilmez, hiçbir banka/ödeme kuruluşuyla konuşulmaz.
13-19 haneli HERHANGİ bir kart numarası kabul edilir (Luhn kontrolü .env'de
SANDBOX_LUHN_KONTROL=True ile açılabilir). Son kullanma ileri bir tarih, CVV 3-4 hane olmalı.
Özel test numaraları:
  4000 0000 0000 0002  → kart reddedildi
  4000 0000 0000 9995  → yetersiz bakiye
"""
import secrets
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache


@dataclass
class KartBilgisi:
    token: str
    son4: str
    marka: str
    ay: int
    yil: int


@dataclass
class OdemeSonucu:
    basarili: bool
    islem_no: str = ""
    hata: str = ""
    kart: KartBilgisi | None = None  # sadece kart kaydedildiyse dolu
    son4: str = ""
    marka: str = ""
    ek: dict = field(default_factory=dict)


class OdemeHatasi(Exception):
    pass


class OdemeSaglayici:
    ad = "base"

    def odeme_al(self, *, tutar: Decimal, siparis_no: str, kart_token: str = None, kayitli_token: str = None,
                 kart_kaydet: bool = False, alici_email: str = "") -> OdemeSonucu:
        raise NotImplementedError

    def iade(self, *, islem_no: str, tutar: Decimal) -> OdemeSonucu:
        raise NotImplementedError

    def kart_kaydet(self, *, kart_token: str, alici_email: str = "") -> KartBilgisi:
        raise NotImplementedError

    def kart_sil(self, *, token: str) -> bool:
        raise NotImplementedError


# --- Sandbox -----------------------------------------------------------------
TEST_KARTLARI = {
    "4242424242424242": "ok",
    "5555555555554444": "ok",
    "4000000000000002": "reddedildi",
    "4000000000009995": "yetersiz_bakiye",
}
HATA_MESAJLARI = {
    "reddedildi": "Kartınız bankanız tarafından reddedildi.",
    "yetersiz_bakiye": "Kartınızda yeterli bakiye yok.",
}


def luhn_gecerli(numara: str) -> bool:
    toplam, cift = 0, False
    for rakam in reversed(numara):
        d = int(rakam)
        if cift:
            d *= 2
            if d > 9:
                d -= 9
        toplam += d
        cift = not cift
    return toplam % 10 == 0


def kart_markasi(numara: str) -> str:
    if numara.startswith("4"):
        return "Visa"
    if numara[:2] in {"51", "52", "53", "54", "55"} or 2221 <= int(numara[:4]) <= 2720:
        return "Mastercard"
    if numara[:2] in {"34", "37"}:
        return "Amex"
    if numara.startswith("9792"):
        return "Troy"
    return "Kart"


class SandboxSaglayici(OdemeSaglayici):
    """Gerçek para hareketi olmayan, tamamen yerel sahte POS."""

    ad = "sandbox"
    GECICI_SURE = 15 * 60  # tek kullanımlık kart token'ı 15 dk geçerli

    # Bu metot gerçek sağlayıcıda tarayıcıdaki JS kütüphanesinin işidir.
    def kart_tokenla(self, *, kart_no, ay, yil, cvv, ad_soyad="") -> dict:
        numara = "".join(c for c in str(kart_no) if c.isdigit())
        hatalar = {}
        if not (13 <= len(numara) <= 19):
            hatalar["kart_no"] = "Kart numarası 13-19 haneli olmalı."
        elif settings.DUCKCINE.get("SANDBOX_LUHN_KONTROL") and not luhn_gecerli(numara):
            # Gerçek kartlardaki matematiksel doğrulama; simülasyonda varsayılan olarak kapalı
            hatalar["kart_no"] = "Kart numarası geçersiz."
        try:
            ay, yil = int(ay), int(yil)
            if yil < 100:
                yil += 2000
            bugun = date.today()
            if not (1 <= ay <= 12) or (yil, ay) < (bugun.year, bugun.month):
                hatalar["son_kullanma"] = "Son kullanma tarihi geçersiz veya geçmiş."
        except (TypeError, ValueError):
            hatalar["son_kullanma"] = "Son kullanma tarihi geçersiz."
        cvv = str(cvv or "")
        if not (cvv.isdigit() and len(cvv) in (3, 4)):
            hatalar["cvv"] = "CVV 3 veya 4 haneli olmalı."
        if hatalar:
            raise OdemeHatasi(hatalar)

        davranis = TEST_KARTLARI.get(numara, "ok")
        token = "sbx_tok_" + secrets.token_urlsafe(18)
        # Tam kart numarası ve CVV saklanmaz; sadece davranış ve görüntüleme bilgisi.
        cache.set(
            f"sbx:{token}",
            {"davranis": davranis, "son4": numara[-4:], "marka": kart_markasi(numara), "ay": ay, "yil": yil},
            self.GECICI_SURE,
        )
        return {"kart_token": token, "son4": numara[-4:], "marka": kart_markasi(numara)}

    def _gecici_tuket(self, kart_token):
        veri = cache.get(f"sbx:{kart_token}")
        if not veri:
            raise OdemeHatasi("Kart oturumu geçersiz veya süresi dolmuş. Kart bilgilerini yeniden girin.")
        cache.delete(f"sbx:{kart_token}")  # tek kullanımlık
        return veri

    @staticmethod
    def _kalici_token(veri):
        # Davranış token içinde kodlanır ki kayıtlı kartlar da test edilebilsin.
        return f"sbx_card_{veri['davranis']}_{veri['son4']}_{veri['marka']}_{veri['ay']}_{veri['yil']}_{secrets.token_hex(6)}"

    @staticmethod
    def _kalici_coz(token):
        parcalar = token.split("_")
        # sbx _ card _ davranis(...) _ son4 _ marka _ ay _ yil _ rnd
        if len(parcalar) < 8 or not token.startswith("sbx_card_"):
            raise OdemeHatasi("Kayıtlı kart bulunamadı.")
        davranis = "_".join(parcalar[2:-5])
        return {"davranis": davranis, "son4": parcalar[-5], "marka": parcalar[-4], "ay": int(parcalar[-3]), "yil": int(parcalar[-2])}

    def odeme_al(self, *, tutar, siparis_no, kart_token=None, kayitli_token=None, kart_kaydet=False, alici_email=""):
        if kayitli_token:
            veri = self._kalici_coz(kayitli_token)
        elif kart_token:
            veri = self._gecici_tuket(kart_token)
        else:
            raise OdemeHatasi("Kart bilgisi eksik.")

        if veri["davranis"] != "ok":
            return OdemeSonucu(False, hata=HATA_MESAJLARI.get(veri["davranis"], "Ödeme başarısız."),
                               son4=veri["son4"], marka=veri["marka"])

        sonuc = OdemeSonucu(True, islem_no="sbx_pay_" + secrets.token_hex(8), son4=veri["son4"], marka=veri["marka"])
        if kart_kaydet and not kayitli_token:
            sonuc.kart = KartBilgisi(self._kalici_token(veri), veri["son4"], veri["marka"], veri["ay"], veri["yil"])
        return sonuc

    def kart_kaydet(self, *, kart_token, alici_email=""):
        veri = self._gecici_tuket(kart_token)
        return KartBilgisi(self._kalici_token(veri), veri["son4"], veri["marka"], veri["ay"], veri["yil"])

    def iade(self, *, islem_no, tutar):
        if not islem_no:
            return OdemeSonucu(False, hata="İşlem numarası yok.")
        return OdemeSonucu(True, islem_no="sbx_ref_" + secrets.token_hex(8))

    def kart_sil(self, *, token):
        return True


def saglayici_getir(ad: str | None = None) -> OdemeSaglayici:
    ad = ad or settings.DUCKCINE["ODEME_SAGLAYICI"]
    if ad == "sandbox":
        return SandboxSaglayici()
    # elif ad == "iyzico": return IyzicoSaglayici()   # iyzipay paketiyle eklenebilir
    raise OdemeHatasi(f"Tanımsız ödeme sağlayıcısı: {ad}")
