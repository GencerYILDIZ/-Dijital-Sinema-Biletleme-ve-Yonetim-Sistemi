"""support uygulamasının tabloları. Her tablo bu klasörde ayrı bir dosyada durur.

Diğer dosyalar tabloları eskisi gibi `from support.models import ...` ile kullanır.
"""

# Tablolar

from .sss import SSS  # noqa: E402
from .destek_mesaji import DestekMesaji  # noqa: E402
from .destek_yaniti import DestekYaniti  # noqa: E402


__all__ = ["SSS", "DestekMesaji", "DestekYaniti"]
