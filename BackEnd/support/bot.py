"""
Yardım botu: kullanıcı serbest metin yazamaz, sadece SSS kimliği gönderir.
Django onaylı cevabı (ve gerekirse kullanıcının kendi bilet bilgisini) yerel
yapay zekâ modeline (Gemma) katı bir sistem talimatıyla verir; model sadece bu
bilgiyi doğal dille anlatır. Model kapalı/yavaşsa hazır cevap aynen döner.

Desteklenen yerel sunucular (.env > BOT_SAGLAYICI):
  ollama   → http://localhost:11434   (varsayılan)
  lmstudio → http://localhost:1234    (LM Studio > Developer > Start Server)

Model adı .env'de yanlış yazılmışsa sunucudaki ilk "gemma" modeli otomatik seçilir.
Bağlantıyı denemek için:  python manage.py bot_test
"""
import json
import logging
import time
import urllib.error
import urllib.request

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger("duckcine")

SISTEM_TALIMATI = (
    "Sen {site} sinemasının yardım asistanısın. SADECE sana verilen 'ONAYLI BİLGİ' ve "
    "'KULLANICI BİLGİSİ' bölümlerindeki bilgileri kullan. Kendi bilginden bilgi ekleme, "
    "tahmin yürütme, fiyat/tarih uydurma. Türkçe, kısa (en fazla 4 cümle), nazik ve samimi yaz. "
    "Kullanıcı bilgisi varsa cevabı onun biletine göre kişiselleştir. Madde işareti veya "
    "başlık kullanma. Bilgi soruyu karşılamıyorsa 'Bu konuda destek formundan bize yazabilirsiniz.' de."
)

_model_onbellek = {}  # {(saglayici, url): (model_adi, zaman)}


class BotHatasi(Exception):
    pass


def _ayar():
    a = settings.DUCKCINE
    saglayici = (a.get("BOT_SAGLAYICI") or "ollama").lower()
    if saglayici == "lmstudio":
        return saglayici, a.get("LMSTUDIO_URL", "http://localhost:1234").rstrip("/"), a.get("LMSTUDIO_MODEL", "")
    return "ollama", a["OLLAMA_URL"].rstrip("/"), a["OLLAMA_MODEL"]


def _istek(url, govde=None, timeout=5.0):
    veri = json.dumps(govde, ensure_ascii=False).encode("utf-8") if govde is not None else None
    req = urllib.request.Request(
        url, data=veri, headers={"Content-Type": "application/json"}, method="POST" if veri else "GET"
    )
    with urllib.request.urlopen(req, timeout=timeout) as yanit:
        return json.loads(yanit.read().decode("utf-8"))


def modelleri_listele():
    """Sunucudaki model adlarını döndürür. Sunucuya ulaşılamazsa BotHatasi."""
    saglayici, url, _ = _ayar()
    try:
        if saglayici == "lmstudio":
            return [m["id"] for m in _istek(url + "/v1/models").get("data", [])]
        return [m["name"] for m in _istek(url + "/api/tags").get("models", [])]
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise BotHatasi(f"{saglayici} sunucusuna ulaşılamadı ({url}): {e}")


_bildirilen = set()


def model_sec():
    """.env'deki model sunucuda varsa onu, yoksa ilk gemma modelini (yoksa ilk modeli) seçer."""
    saglayici, url, istenen = _ayar()
    anahtar = (saglayici, url, istenen)
    kayit = _model_onbellek.get(anahtar)
    if kayit and time.time() - kayit[1] < 300:
        return kayit[0]
    modeller = modelleri_listele()
    if not modeller:
        raise BotHatasi(f"{saglayici} sunucusunda hiç model yok. Önce bir Gemma modeli indirin.")
    secilen = None
    ayni_aile = False
    if istenen:
        istenen_l = istenen.lower()
        secilen = next((m for m in modeller if m.lower() == istenen_l), None)
        if not secilen:  # "gemma4" yazıldıysa "gemma4:e4b" / "gemma4:latest" gibi etiketleri de kabul et
            taban = istenen_l.split(":")[0]
            secilen = next((m for m in modeller if m.lower().split(":")[0] == taban), None)
            ayni_aile = bool(secilen)
    if not secilen:
        secilen = next((m for m in modeller if "gemma" in m.lower() and "code" not in m.lower()), None)
    secilen = secilen or modeller[0]
    # Bilgi mesajı sunucu çalıştığı sürece sadece BİR kez yazılır (her 5 dakikada bir tekrarlanmaz).
    if istenen and secilen != istenen and (istenen, secilen) not in _bildirilen:
        _bildirilen.add((istenen, secilen))
        if ayni_aile:
            logger.info("Bot modeli: '%s' → '%s' kullanılıyor (.env'de OLLAMA_MODEL=%s yazarsanız bu mesaj çıkmaz).", istenen, secilen, secilen)
        else:
            logger.warning("Bot modeli '%s' Ollama'da yok; '%s' kullanılıyor. Doğru ad için: ollama list", istenen, secilen)
    _model_onbellek[anahtar] = (secilen, time.time())
    return secilen


def _temizle(metin):
    metin = (metin or "").strip()
    for bitis in ("</think>", "<|end_of_thought|>"):
        if bitis in metin:
            metin = metin.split(bitis, 1)[1].strip()
    return metin


def sohbet(mesajlar, timeout=None):
    """Seçili yerel modele mesajları gönderir, cevap metnini döndürür."""
    saglayici, url, _ = _ayar()
    model = model_sec()
    timeout = timeout or settings.DUCKCINE["OLLAMA_TIMEOUT"]
    try:
        if saglayici == "lmstudio":
            veri = _istek(
                url + "/v1/chat/completions",
                {"model": model, "messages": mesajlar, "temperature": 0.2, "max_tokens": 600, "stream": False},
                timeout,
            )
            metin = veri["choices"][0]["message"].get("content", "")
        else:
            govde = {
                "model": model,
                "stream": False,
                "think": False,       # Gemma 4 gibi "düşünen" modellerde düşünme adımını kapat
                "keep_alive": "30m",  # model bellekte kalsın, sonraki cevaplar hızlı gelsin
                "options": {"temperature": 0.2, "num_predict": 600},
                "messages": mesajlar,
            }
            try:
                veri = _istek(url + "/api/chat", govde, timeout)
            except urllib.error.HTTPError as e:
                # Eski Ollama sürümleri / düşünmeyen modeller "think" alanını reddedebilir
                if e.code == 400 and "think" in e.read().decode("utf-8", "replace").lower():
                    govde.pop("think")
                    veri = _istek(url + "/api/chat", govde, timeout)
                else:
                    raise
            mesaj = veri.get("message") or {}
            metin = mesaj.get("content", "")
            if not metin.strip() and mesaj.get("thinking"):
                # Model yine de sadece düşündüyse, düşünmeyi kapatma talimatıyla bir kez daha dene
                govde["messages"] = mesajlar[:-1] + [
                    {**mesajlar[-1], "content": mesajlar[-1]["content"] + "\n\n/no_think Doğrudan cevabı yaz."}
                ]
                govde["options"]["num_predict"] = 1200
                veri = _istek(url + "/api/chat", govde, timeout)
                metin = (veri.get("message") or {}).get("content", "")
    except urllib.error.HTTPError as e:
        hata_metni = e.read().decode("utf-8", "replace")[:300]
        _model_onbellek.clear()
        raise BotHatasi(f"Model hatası ({e.code}): {hata_metni}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise BotHatasi(f"Modele ulaşılamadı veya {timeout:.0f} sn içinde cevap gelmedi: {e}")
    metin = _temizle(metin)
    if not metin:
        raise BotHatasi("Model boş cevap döndürdü.")
    return metin


def kullanici_baglami(kullanici):
    if not kullanici or not kullanici.is_authenticated:
        return ""
    from orders.models import Bilet

    biletler = (
        Bilet.objects.filter(kullanici=kullanici, durum=Bilet.SATILDI, seans__baslangic__gt=timezone.now())
        .select_related("seans__film", "seans__salon", "koltuk")
        .order_by("seans__baslangic")[:3]
    )
    satirlar = []
    for b in biletler:
        yerel = timezone.localtime(b.seans.baslangic)
        satirlar.append(
            f"- {b.seans.film.ad} ({b.seans.get_dil_display()}), {yerel:%d.%m.%Y %H:%M}, {b.seans.salon.ad}, koltuk {b.koltuk.kod}, "
            f"bilet no {b.bilet_no}, iptal edilebilir: {'evet' if b.iptal_edilebilir_mi() else 'hayır'}"
        )
    ad = kullanici.ad_soyad.split()[0] if kullanici.ad_soyad else ""
    if not satirlar:
        return f"Kullanıcının adı: {ad}. Yaklaşan bileti yok."
    return f"Kullanıcının adı: {ad}. Yaklaşan biletleri:\n" + "\n".join(satirlar)


def mesajlari_hazirla(sss, kullanici=None):
    baglam = kullanici_baglami(kullanici) if sss.kisisel_bilgi else ""
    kullanici_mesaji = f"SORU: {sss.soru}\n\nONAYLI BİLGİ:\n{sss.cevap}"
    if baglam:
        kullanici_mesaji += f"\n\nKULLANICI BİLGİSİ:\n{baglam}"
    return [
        {"role": "system", "content": SISTEM_TALIMATI.format(site=settings.DUCKCINE["SITE_ADI"])},
        {"role": "user", "content": kullanici_mesaji},
    ]


def ollama_sor(sss, kullanici=None):
    """(cevap_metni, kaynak) döndürür. kaynak: 'gemma' veya 'sss'. (Adı geriye uyumluluk için korundu.)"""
    if not settings.DUCKCINE["BOT_AKTIF"]:
        return sss.cevap, "sss"
    try:
        return sohbet(mesajlari_hazirla(sss, kullanici)), "gemma"
    except BotHatasi as e:
        logger.info("Yerel model kullanılamadı, hazır cevap dönülüyor: %s", e)
        return sss.cevap, "sss"
