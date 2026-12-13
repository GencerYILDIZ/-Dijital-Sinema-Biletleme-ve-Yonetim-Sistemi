from django.db import connection
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie

from .api import ok, yontem


@never_cache          # sayfa her seferinde güncel gelsin (css/js adresleri ?v=sürüm ile değişir)
@ensure_csrf_cookie
def index(request):
    """Tek sayfa uygulamanın kabuğu: FrontEnd/index.html."""
    return render(request, "index.html")


@yontem("GET")
def saglik(request):
    with connection.cursor() as c:
        c.execute("SELECT 1")
    return ok({"durum": "calisiyor", "zaman": timezone.now().isoformat(), "veritabani": connection.vendor})


# --- Arka plan videosu ----------------------------------------------------------
# Django'nun statik dosya sunucusu "Range" (parça parça gönderme) desteklemez; iPhone/Safari
# video oynatmak için buna ihtiyaç duyar. Bu küçük görünüm FrontEnd/video klasöründeki
# videoları parça destekli ve önbelleklenebilir şekilde sunar.
import mimetypes
import os
import re

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.utils.http import http_date

_VIDEO_ADI = re.compile(r"^[a-z0-9-]+\.(mp4|webm)$")
_PARCA_MAX = 2 * 1024 * 1024   # tek yanıtta en fazla 2 MB


def video(request, ad):
    if not _VIDEO_ADI.match(ad):
        raise Http404
    yol = os.path.join(settings.FRONTEND_DIR, "video", ad)
    if not os.path.isfile(yol):
        raise Http404
    boyut = os.path.getsize(yol)
    tur = mimetypes.guess_type(yol)[0] or ("video/webm" if ad.endswith(".webm") else "video/mp4")
    aralik = re.match(r"bytes=(\d*)-(\d*)$", request.META.get("HTTP_RANGE", "").strip())
    if aralik and (aralik.group(1) or aralik.group(2)):
        if aralik.group(1):
            bas = int(aralik.group(1))
            son = int(aralik.group(2)) if aralik.group(2) else boyut - 1
        else:                                  # "bytes=-500" → son 500 bayt
            bas = max(0, boyut - int(aralik.group(2)))
            son = boyut - 1
        son = min(son, boyut - 1, bas + _PARCA_MAX - 1)
        if bas >= boyut or bas > son:
            r = HttpResponse(status=416)
            r["Content-Range"] = f"bytes */{boyut}"
            return r
        with open(yol, "rb") as f:
            f.seek(bas)
            veri = f.read(son - bas + 1)
        r = HttpResponse(veri, status=206, content_type=tur)
        r["Content-Range"] = f"bytes {bas}-{son}/{boyut}"
    else:
        r = FileResponse(open(yol, "rb"), content_type=tur)
        r["Content-Length"] = str(boyut)
    r["Accept-Ranges"] = "bytes"
    r["Cache-Control"] = "public, max-age=86400"
    r["Last-Modified"] = http_date(os.path.getmtime(yol))
    return r
