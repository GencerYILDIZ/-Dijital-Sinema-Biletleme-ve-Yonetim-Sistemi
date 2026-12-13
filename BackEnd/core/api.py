"""
API için ortak yardımcılar: JSON gövde okuma, standart yanıtlar,
giriş zorunluluğu, HTTP yöntemi kısıtlama ve rate limiting.

Tüm hata yanıtları aynı şekildedir:
    {"ok": false, "hata": "Okunabilir mesaj", "kod": "makine_kodu", "alanlar": {...}}
Ön yüz "hata" alanını formun altında kırmızı yazı olarak gösterebilir.
"""
import functools
import json
import logging

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse

logger = logging.getLogger("duckcine")


class ApiHatasi(Exception):
    """View içinden fırlatılınca JsonExceptionMiddleware tarafından yanıta çevrilir."""

    def __init__(self, mesaj, kod="hata", durum=400, alanlar=None, ek=None):
        super().__init__(mesaj)
        self.mesaj = mesaj
        self.kod = kod
        self.durum = durum
        self.alanlar = alanlar or {}
        self.ek = ek or {}


def ok(veri=None, durum=200, **ekstra):
    govde = {"ok": True}
    if veri is not None:
        govde.update(veri if isinstance(veri, dict) else {"veri": veri})
    govde.update(ekstra)
    return JsonResponse(govde, status=durum, json_dumps_params={"ensure_ascii": False})


def hata(mesaj, kod="hata", durum=400, alanlar=None, **ekstra):
    govde = {"ok": False, "hata": mesaj, "kod": kod}
    if alanlar:
        govde["alanlar"] = alanlar
    govde.update(ekstra)
    return JsonResponse(govde, status=durum, json_dumps_params={"ensure_ascii": False})


def json_govde(request):
    """İstek gövdesini sözlük olarak döndürür; JSON değilse form verisine düşer."""
    if request.content_type == "application/json":
        if not request.body:
            return {}
        try:
            veri = json.loads(request.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ApiHatasi("Geçersiz JSON gövdesi.", "gecersiz_json")
        if not isinstance(veri, dict):
            raise ApiHatasi("JSON gövdesi bir nesne olmalı.", "gecersiz_json")
        return veri
    return request.POST.dict()


def zorunlu(veri, *alanlar):
    """Eksik alanları toplu olarak bildirir."""
    eksik = {a: "Bu alan zorunlu." for a in alanlar if veri.get(a) in (None, "", [])}
    if eksik:
        raise ApiHatasi("Lütfen zorunlu alanları doldurun.", "eksik_alan", alanlar=eksik)
    return [veri.get(a) for a in alanlar]


def yontem(*izinli):
    """@yontem("GET", "POST") – izin verilmeyen yöntemde 405 döner."""

    def dekorator(view):
        @functools.wraps(view)
        def sarmal(request, *args, **kwargs):
            if request.method not in izinli:
                return hata("Bu yöntem desteklenmiyor.", "yontem_yok", 405)
            return view(request, *args, **kwargs)

        return sarmal

    return dekorator


def giris_gerekli(view):
    @functools.wraps(view)
    def sarmal(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return hata("Bu işlem için giriş yapmalısınız.", "giris_gerekli", 401)
        return view(request, *args, **kwargs)

    return sarmal


def yetkili_gerekli(view):
    @functools.wraps(view)
    def sarmal(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return hata("Bu işlem için giriş yapmalısınız.", "giris_gerekli", 401)
        if not request.user.is_staff:
            return hata("Bu işlem için yetkiniz yok.", "yetki_yok", 403)
        return view(request, *args, **kwargs)

    return sarmal


def istemci_ip(request):
    # Cloudflare / ters vekil arkasında gerçek IP
    for baslik in ("HTTP_CF_CONNECTING_IP", "HTTP_X_REAL_IP"):
        if request.META.get(baslik):
            return request.META[baslik]
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "0.0.0.0")


def rate_limit(anahtar, anahtar_fn=None):
    """
    Basit sabit pencere rate limiter. Limitler settings.DUCKCINE["RATE_LIMITS"]
    içinde (istek, saniye) olarak tanımlıdır. Varsayılan anahtar IP adresidir;
    giriş yapmış kullanıcı için kullanıcı kimliği de eklenir.
    """

    def dekorator(view):
        @functools.wraps(view)
        def sarmal(request, *args, **kwargs):
            limit, pencere = settings.DUCKCINE["RATE_LIMITS"].get(anahtar, (60, 60))
            kimlik = anahtar_fn(request) if anahtar_fn else istemci_ip(request)
            if request.user.is_authenticated:
                kimlik = f"{kimlik}:u{request.user.pk}"
            cache_key = f"rl:{anahtar}:{kimlik}"
            # add() anahtar yoksa pencere süresiyle oluşturur; incr() atomik artırır.
            cache.add(cache_key, 0, pencere)
            try:
                sayi = cache.incr(cache_key)
            except ValueError:  # pencere tam o an doldu
                cache.set(cache_key, 1, pencere)
                sayi = 1
            if sayi > limit:
                logger.warning("Rate limit aşıldı: %s %s", anahtar, kimlik)
                resp = hata(
                    "Çok fazla deneme yaptınız. Lütfen biraz sonra tekrar deneyin.",
                    "cok_fazla_istek",
                    429,
                )
                resp["Retry-After"] = str(pencere)
                return resp
            return view(request, *args, **kwargs)

        return sarmal

    return dekorator


def tam_sayi(deger, alan="id"):
    try:
        return int(deger)
    except (TypeError, ValueError):
        raise ApiHatasi(f"Geçersiz {alan}.", "gecersiz_deger", alanlar={alan: "Sayı olmalı."})
