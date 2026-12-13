"""accounts uygulamasının tabloları. Her tablo bu klasörde ayrı bir dosyada durur.

Diğer dosyalar tabloları eskisi gibi `from accounts.models import ...` ile kullanır.
"""

# Tablolar

from .kullanici import Kullanici  # noqa: E402
from .dogrulama_kodu import DogrulamaKodu  # noqa: E402
from .bildirim import Bildirim  # noqa: E402


__all__ = ["Kullanici", "DogrulamaKodu", "Bildirim"]
