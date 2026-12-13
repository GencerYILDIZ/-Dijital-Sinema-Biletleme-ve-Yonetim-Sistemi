import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404

from .api import ApiHatasi, hata

logger = logging.getLogger("duckcine")


def _cikis_anahtari(user_id):
    return f"cikis_yapti:{user_id}"


def cikis_isaretle(user_id):
    """Çıkış yapan kullanıcıyı çevrimiçi süresi dolana kadar çevrimdışı say."""
    get_user_model().objects.filter(pk=user_id).update(son_gorulme=timezone.now())
    cache.set(_cikis_anahtari(user_id), True, settings.CEVRIMICI_SANIYE + 5)


def cikis_yapanlar(user_idler):
    """Verilen kullanıcılardan az önce çıkış yapmış olanların id'leri."""
    anahtarlar = {_cikis_anahtari(i): i for i in user_idler}
    return {anahtarlar[k] for k in cache.get_many(list(anahtarlar))}


class SonGorulmeMiddleware:
    """
    Giriş yapmış kullanıcının "son görülme" zamanını kaydeder (Admin › Kullanıcılar'daki
    çevrimiçi / çevrimdışı sayısı buradan gelir). Veritabanına her istekte değil,
    en fazla 30 saniyede bir yazılır.
    """

    YAZMA_ARALIGI = timedelta(seconds=30)

    def __init__(self, get_response):
        self.get_response = get_response

    def _guncelle(self, user):
        if user is None or not user.is_authenticated:
            return False
        cache.delete(_cikis_anahtari(user.pk))       # tekrar giriş yaptıysa çıkış işareti kalkar
        simdi = timezone.now()
        if user.son_gorulme is None or simdi - user.son_gorulme >= self.YAZMA_ARALIGI:
            get_user_model().objects.filter(pk=user.pk).update(son_gorulme=simdi)
            user.son_gorulme = simdi
        return True

    def __call__(self, request):
        # İstek işlenmeden önce yazılır ki çevrimiçi listesine bakan yönetici kendini de görsün
        once_yazildi = self._guncelle(getattr(request, "user", None))
        response = self.get_response(request)
        if not once_yazildi:                      # bu istekte giriş yapıldıysa
            self._guncelle(getattr(request, "user", None))
        return response


class JsonExceptionMiddleware:
    """/api/ altındaki isteklerde hataları HTML yerine JSON olarak döndürür."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # CSRF reddi gibi middleware kaynaklı HTML 403'leri de JSON'a çevir
        if (
            request.path.startswith("/api/")
            and response.status_code == 403
            and "text/html" in response.get("Content-Type", "")
        ):
            return hata("Güvenlik doğrulaması başarısız (CSRF). Sayfayı yenileyip tekrar deneyin.", "csrf", 403)
        return response

    def process_exception(self, request, exc):
        if not request.path.startswith("/api/"):
            return None
        if isinstance(exc, ApiHatasi):
            return hata(exc.mesaj, exc.kod, exc.durum, exc.alanlar or None, **exc.ek)
        if isinstance(exc, Http404):
            return hata("Kayıt bulunamadı.", "bulunamadi", 404)
        if isinstance(exc, PermissionDenied):
            return hata("Bu işlem için yetkiniz yok.", "yetki_yok", 403)
        if isinstance(exc, ValidationError):
            alanlar = getattr(exc, "message_dict", None)
            return hata(" ".join(exc.messages), "gecersiz", 400, alanlar)
        logger.exception("Beklenmeyen API hatası: %s", request.path)
        mesaj = f"Sunucu hatası: {exc}" if settings.DEBUG else "Beklenmeyen bir hata oluştu."
        return hata(mesaj, "sunucu_hatasi", 500)
