"""orders uygulamasının tabloları. Her tablo bu klasörde ayrı bir dosyada durur.

Diğer dosyalar tabloları eskisi gibi `from orders.models import ...` ile kullanır.
"""

import secrets


# Yardımcı fonksiyonlar burada kalmalı: migration dosyaları bunlara
# "orders.models.<ad>" yoluyla erişiyor.
def _kod(on_ek, uzunluk=8):
    alfabe = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # karışan karakterler (0/O, 1/I) yok
    return on_ek + "".join(secrets.choice(alfabe) for _ in range(uzunluk))


def yeni_siparis_no():
    return _kod("SP-", 10)


def yeni_bilet_no():
    return _kod("DC-", 8)

# Tablolar
from .siparis import Siparis  # noqa: E402
from .bilet import BiletQuerySet, Bilet  # noqa: E402
from .kayitli_kart import KayitliKart  # noqa: E402
from .fatura import Fatura  # noqa: E402
from .giris import GirisAyari, GirisKaydi, KioskCihazi  # noqa: E402
from .bakiye import BakiyeHareketi  # noqa: E402

__all__ = ["Siparis", "BiletQuerySet", "Bilet", "KayitliKart", "Fatura", "GirisAyari", "GirisKaydi", "KioskCihazi", "BakiyeHareketi", "_kod", "yeni_siparis_no", "yeni_bilet_no"]
