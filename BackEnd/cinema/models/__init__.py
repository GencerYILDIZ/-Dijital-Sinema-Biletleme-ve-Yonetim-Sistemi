"""cinema uygulamasının tabloları. Her tablo bu klasörde ayrı bir dosyada durur.

Diğer dosyalar tabloları eskisi gibi `from cinema.models import ...` ile kullanır.
"""

import re
from urllib.parse import parse_qs, urlparse

from django.core.exceptions import ValidationError


# Yardımcı fonksiyonlar burada kalmalı: migration dosyaları bunlara
# "cinema.models.<ad>" yoluyla erişiyor.
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_ALAN_ADLARI = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtu.be"}


def youtube_video_id(adres):
    """YouTube bağlantısından 11 karakterlik video kimliğini çıkarır; YouTube değilse None döner.
    Desteklenen biçimler: youtube.com/watch?v=ID, youtu.be/ID, youtube.com/shorts/ID,
    youtube.com/embed/ID, youtube.com/live/ID"""
    adres = (adres or "").strip()
    if not adres:
        return None
    if "://" not in adres:
        adres = "https://" + adres
    try:
        p = urlparse(adres)
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or (p.hostname or "").lower() not in YOUTUBE_ALAN_ADLARI:
        return None
    host = p.hostname.lower()
    parcalar = [x for x in p.path.split("/") if x]
    if host.endswith("youtu.be"):
        vid = parcalar[0] if parcalar else ""
    elif parcalar[:1] == ["watch"]:
        vid = (parse_qs(p.query).get("v") or [""])[0]
    elif len(parcalar) >= 2 and parcalar[0] in ("shorts", "embed", "live", "v"):
        vid = parcalar[1]
    else:
        vid = ""
    return vid if YOUTUBE_ID.match(vid) else None


def youtube_adresi(adres):
    """Bağlantıyı standart https://www.youtube.com/watch?v=ID biçimine çevirir (YouTube değilse None)."""
    vid = youtube_video_id(adres)
    return f"https://www.youtube.com/watch?v={vid}" if vid else None


def youtube_dogrula(adres):
    if adres and not youtube_video_id(adres):
        raise ValidationError("Sadece YouTube video bağlantısı girin (ör. https://www.youtube.com/watch?v=...).")

# Tablolar
from .tur import Tur  # noqa: E402
from .etiket import Etiket  # noqa: E402
from .film import Film  # noqa: E402
from .salon import Salon  # noqa: E402
from .koltuk import Koltuk  # noqa: E402
from .seans import SeansQuerySet, Seans  # noqa: E402

__all__ = ["Tur", "Etiket", "Film", "Salon", "Koltuk", "SeansQuerySet", "Seans", "YOUTUBE_ID", "YOUTUBE_ALAN_ADLARI", "youtube_video_id", "youtube_adresi", "youtube_dogrula"]
