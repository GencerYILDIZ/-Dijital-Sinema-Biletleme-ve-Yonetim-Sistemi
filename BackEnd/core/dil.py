"""
Sitenin dili (Türkçe / İngilizce).

Kullanıcı navbardaki TR/EN düğmesiyle seçer; seçim "dc_dil" çerezinde durur.
DilMiddleware her istekte çerezi okur, aktif() o isteğin dilini verir.
Arayüz yazıları tarayıcıda çevrilir (FrontEnd/js/ceviri.js); sunucu sadece
içerikte dili dikkate alır: film konusu (konu_en) ve tür adları.
Yönetim ekranları her zaman Türkçe veriyle çalışır (yonetici_verisi ile).
"""
from contextlib import contextmanager
from contextvars import ContextVar

DILLER = ("tr", "en")
_dil = ContextVar("dc_dil", default="tr")

# Sık kullanılan tür adlarının İngilizcesi (yöneticinin eklediği başka türler Türkçe kalır)
TUR_EN = {
    "aksiyon": "Action", "animasyon": "Animation", "bilim kurgu": "Science Fiction", "biyografi": "Biography",
    "dram": "Drama", "fantastik": "Fantasy", "macera": "Adventure", "suç": "Crime", "tarih": "History",
    "komedi": "Comedy", "korku": "Horror", "gerilim": "Thriller", "romantik": "Romance", "belgesel": "Documentary",
    "aile": "Family", "müzikal": "Musical", "müzik": "Music", "savaş": "War", "western": "Western", "gizem": "Mystery",
    "polisiye": "Crime", "spor": "Sport", "kara film": "Film Noir", "kısa film": "Short Film", "çocuk": "Kids",
}


def aktif():
    return _dil.get()


def ingilizce_mi():
    return _dil.get() == "en"


def tur_adi(ad):
    """Tür adını aktif dile göre döndürür."""
    if ingilizce_mi():
        return TUR_EN.get(ad.strip().lower().replace("i̇", "i"), ad)
    return ad


@contextmanager
def yonetici_verisi():
    """Yönetim ekranında içerik her zaman Türkçe (veritabanındaki hali) gösterilsin."""
    belirtec = _dil.set("tr")
    try:
        yield
    finally:
        _dil.reset(belirtec)


class DilMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        dil = request.COOKIES.get("dc_dil", "tr")
        belirtec = _dil.set(dil if dil in DILLER else "tr")
        try:
            return self.get_response(request)
        finally:
            _dil.reset(belirtec)
