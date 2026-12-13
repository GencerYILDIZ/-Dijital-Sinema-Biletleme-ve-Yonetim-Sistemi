"""
Ön yüz dosyaları için sürüm numarası (önbellek kırıcı).

index.html'de her css/js adresinin sonuna ?v=<sürüm> eklenir. Sürüm, FrontEnd
klasöründeki css/js dosyalarının en son değiştirilme zamanından üretilir;
bir dosya güncellenince adres değişir ve tarayıcı eski kopyayı kullanamaz
(Ctrl+F5 yapmaya gerek kalmaz).
"""
import os

from django.conf import settings

_onbellek = {"zaman": None, "surum": "1"}


def _hesapla():
    en_son = 0
    for klasor in ("css", "js"):
        yol = os.path.join(settings.FRONTEND_DIR, klasor)
        try:
            for ad in os.listdir(yol):
                en_son = max(en_son, os.path.getmtime(os.path.join(yol, ad)))
        except OSError:
            pass
    return str(int(en_son)) if en_son else "1"


def statik_surum(request):
    # Geliştirmede her istekte bakılır (20 kadar dosya, çok hızlı);
    # canlıda sunucu açılırken bir kez hesaplanır.
    if settings.DEBUG or _onbellek["zaman"] is None:
        _onbellek["surum"] = _hesapla()
        _onbellek["zaman"] = True
    return {"SURUM": _onbellek["surum"]}
