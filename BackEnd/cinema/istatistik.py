"""
Admin Paneli › Seanslar, Geçmiş Seanslar ve İstatistik (sadece yetkili kullanıcı).

  GET /api/admin/seanslar/?gecmis=0|1&film=&salon=&bas=YYYY-AA-GG&bit=YYYY-AA-GG
      Tüm filmlerin gelecek seansları (gecmis=0) ya da geçmiş seans kayıtları (gecmis=1),
      satılan bilet, kapasite, doluluk ve hasılatlarıyla. Geçmişte varsayılan aralık son 30 gün.
  GET /api/admin/istatistik/?gun=30&film=&salon=
      Geçmiş seanslardan doluluk istatistikleri: saate, haftanın gününe, filme, salona ve dile göre;
      gün × saat ısı haritası, film × saat tablosu ve saat planlaması için kısa öneriler.

Doluluk = satılan bilet / salonun kapasitesi (salonun bugünkü açık koltuk sayısı).
Satışa kapatılmış ve hiç bilet satılmamış seanslar istatistiğe katılmaz (ortalamayı bozmasın).
"""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from core.api import ApiHatasi, ok, yetkili_gerekli, yontem
from orders.models import Bilet

from .models import Film, Koltuk, Salon, Seans

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MAKS_SATIR = 1000


# ------------------------------------------------------------------ ortak
def _kapasiteler():
    return dict(
        Koltuk.objects.filter(aktif=True).order_by().values("salon").annotate(n=Count("id")).values_list("salon", "n")
    )


def _satislar(seanslar):
    """{seans_id: (bilet_sayisi, hasilat)} — sadece satılmış (iptal edilmemiş) biletler."""
    sonuc = {}
    satirlar = (
        Bilet.objects.filter(seans__in=seanslar, durum=Bilet.SATILDI).order_by()
        .values("seans").annotate(n=Count("id"), tutar=Sum("fiyat"))
    )
    for r in satirlar:
        sonuc[r["seans"]] = (r["n"], r["tutar"] or Decimal("0"))
    return sonuc


def _tarih(metin):
    try:
        return date.fromisoformat(metin) if metin else None
    except ValueError:
        raise ApiHatasi("Tarih YYYY-AA-GG biçiminde olmalı.", "gecersiz")


def _gun_basi(g):
    return timezone.make_aware(datetime.combine(g, time.min))


def _filtrele(qs, request):
    film = request.GET.get("film")
    salon = request.GET.get("salon")
    if film and film.isdigit():
        qs = qs.filter(film_id=int(film))
    if salon and salon.isdigit():
        qs = qs.filter(salon_id=int(salon))
    dil = request.GET.get("dil")
    if dil in dict(Seans.DILLER):
        qs = qs.filter(dil=dil)
    return qs


def _oran(pay, payda):
    return round(pay * 100 / payda, 1) if payda else 0.0


# ------------------------------------------------------------------ seans listesi
def seans_listesi(request):
    simdi = timezone.now()
    gecmis = request.GET.get("gecmis") == "1"
    qs = Seans.objects.select_related("film", "salon")
    if gecmis:
        bit = _tarih(request.GET.get("bit")) or timezone.localdate()
        bas = _tarih(request.GET.get("bas")) or (bit - timedelta(days=29))
        if bas > bit:
            bas, bit = bit, bas
        qs = qs.filter(baslangic__lte=simdi, baslangic__gte=_gun_basi(bas), baslangic__lt=_gun_basi(bit + timedelta(days=1)))
        qs = qs.order_by("-baslangic", "salon__ad")
    else:
        qs = qs.filter(baslangic__gt=simdi).order_by("baslangic", "salon__ad")
        gun = _tarih(request.GET.get("bas"))
        if gun:
            qs = qs.filter(baslangic__gte=_gun_basi(gun), baslangic__lt=_gun_basi(gun + timedelta(days=1)))
    qs = _filtrele(qs, request)
    toplam = qs.count()
    seanslar = list(qs[:MAKS_SATIR])
    satis = _satislar(seanslar)
    kapasite = _kapasiteler()
    satirlar = []
    for s in seanslar:
        yerel = timezone.localtime(s.baslangic)
        n, tutar = satis.get(s.id, (0, Decimal("0")))
        kap = kapasite.get(s.salon_id, 0)
        satirlar.append({
            "id": s.id,
            "film_id": s.film_id,
            "film": s.film.ad,
            "film_dublaj": s.film.dublaj,
            "film_altyazi": s.film.altyazi,
            "salon_id": s.salon_id,
            "salon": s.salon.ad,
            "tarih": yerel.date().isoformat(),
            "gun": yerel.strftime("%d.%m.%Y"),
            "gun_adi": GUNLER[yerel.weekday()],
            "saat": yerel.strftime("%H:%M"),
            "dil": s.dil,
            "dil_metin": s.get_dil_display(),
            "fiyat": float(s.fiyat),
            "aktif": s.aktif,
            "satilan": n,
            "kapasite": kap,
            "doluluk": _oran(n, kap),
            "hasilat": float(tutar),
        })
    sayilan = [x for x in satirlar if x["aktif"] or x["satilan"]]
    ozet = {
        "seans": len(sayilan),
        "bilet": sum(x["satilan"] for x in sayilan),
        "hasilat": round(sum(x["hasilat"] for x in sayilan), 2),
        "doluluk": _oran(sum(x["satilan"] for x in sayilan), sum(x["kapasite"] for x in sayilan)),
    }
    cevap = {"seanslar": satirlar, "toplam": toplam, "kesildi": toplam > MAKS_SATIR, "ozet": ozet}
    if gecmis:
        cevap.update({"bas": bas.isoformat(), "bit": bit.isoformat()})
    return ok(cevap)


# ------------------------------------------------------------------ istatistik
class _Toplam:
    __slots__ = ("seans", "bilet", "kapasite", "hasilat")

    def __init__(self):
        self.seans = self.bilet = self.kapasite = 0
        self.hasilat = Decimal("0")

    def ekle(self, bilet, kapasite, hasilat):
        self.seans += 1
        self.bilet += bilet
        self.kapasite += kapasite
        self.hasilat += hasilat

    def dict(self, **ek):
        d = {
            "seans": self.seans,
            "bilet": self.bilet,
            "ort_izleyici": round(self.bilet / self.seans, 1) if self.seans else 0,
            "doluluk": _oran(self.bilet, self.kapasite),
            "hasilat": float(self.hasilat),
        }
        d.update(ek)
        return d


@yontem("GET")
@yetkili_gerekli
def istatistik(request):
    simdi = timezone.now()
    try:
        gun = int(request.GET.get("gun") or 30)
    except ValueError:
        gun = 30
    qs = Seans.objects.filter(baslangic__lte=simdi).select_related("film", "salon")
    if gun > 0:
        qs = qs.filter(baslangic__gte=_gun_basi(timezone.localdate() - timedelta(days=gun - 1)))
    qs = _filtrele(qs, request)
    seanslar = list(qs)
    satis = _satislar(seanslar)
    kapasite = _kapasiteler()

    genel = _Toplam()
    saat, gun_t, film, salon, dil = (defaultdict(_Toplam) for _ in range(5))
    isi = defaultdict(_Toplam)            # (haftanın günü, saat)
    film_saat = defaultdict(_Toplam)      # (film, saat)
    film_adlari, salon_adlari = {}, {}
    en_dolu = None
    for s in seanslar:
        n, tutar = satis.get(s.id, (0, Decimal("0")))
        if not s.aktif and not n:
            continue                      # satışa kapatılmış boş seans: istatistiği bozmasın
        kap = kapasite.get(s.salon_id, 0)
        yerel = timezone.localtime(s.baslangic)
        sa, hg = yerel.strftime("%H:%M"), yerel.weekday()
        for t in (genel, saat[sa], gun_t[hg], film[s.film_id], salon[s.salon_id], dil[s.dil], isi[(hg, sa)], film_saat[(s.film_id, sa)]):
            t.ekle(n, kap, tutar)
        film_adlari[s.film_id] = s.film.ad
        salon_adlari[s.salon_id] = s.salon.ad
        oran = _oran(n, kap)
        if n and (en_dolu is None or oran > en_dolu["doluluk"]):
            en_dolu = {"film": s.film.ad, "salon": s.salon.ad, "tarih": yerel.strftime("%d.%m.%Y"), "saat": sa,
                       "bilet": n, "kapasite": kap, "doluluk": oran}

    saatler = sorted(saat)
    film_listesi = sorted(
        (film[f].dict(id=f, ad=film_adlari[f]) for f in film), key=lambda x: (-x["bilet"], x["ad"])
    )
    for f in film_listesi:
        hucreler = [(sa, film_saat[(f["id"], sa)]) for sa in saatler if (f["id"], sa) in film_saat]
        f["saatler"] = {sa: t.dict() for sa, t in hucreler}
        en_iyi = max(hucreler, key=lambda h: (_oran(h[1].bilet, h[1].kapasite), h[1].bilet), default=None)
        f["en_iyi_saat"] = en_iyi[0] if en_iyi and en_iyi[1].bilet else None

    cevap = {
        "gun": gun,
        "ozet": genel.dict(en_dolu_seans=en_dolu, film_sayisi=len(film)),
        "saatler": [saat[sa].dict(saat=sa) for sa in saatler],
        "gunler": [gun_t[g].dict(gun=GUNLER[g], no=g) for g in range(7) if g in gun_t],
        "isi_haritasi": {
            "saatler": saatler,
            "satirlar": [
                {"gun": GUNLER[g], "hucreler": [isi[(g, sa)].dict() if (g, sa) in isi else None for sa in saatler]}
                for g in range(7)
            ],
        },
        "filmler": film_listesi,
        "salonlar": sorted((salon[x].dict(id=x, ad=salon_adlari[x]) for x in salon), key=lambda x: x["ad"]),
        "diller": [dil[d].dict(dil=d, ad=ad) for d, ad in Seans.DILLER if d in dil],
        "oneriler": _oneriler(saat, gun_t, isi, film_listesi),
    }
    return ok(cevap)


def _oneriler(saat, gun_t, isi, filmler):
    """Saat planlaması için düz cümlelerle kısa yorumlar (en az 3 seansı olan gruplar dikkate alınır)."""
    oneriler = []
    yeterli = lambda d: [(k, t) for k, t in d.items() if t.seans >= 3]
    sira = lambda liste: sorted(liste, key=lambda kt: _oran(kt[1].bilet, kt[1].kapasite))

    s = sira(yeterli(saat))
    if len(s) >= 2:
        (dusuk, td), (yuksek, ty) = s[0], s[-1]
        oneriler.append({"tur": "iyi", "metin": f"En yoğun seans saati {yuksek} (ortalama %{_oran(ty.bilet, ty.kapasite)} doluluk, seans başına {round(ty.bilet / ty.seans, 1)} kişi)."})
        oneriler.append({"tur": "uyari", "metin": f"En boş saat {dusuk} (ortalama %{_oran(td.bilet, td.kapasite)} doluluk). Bu saatteki seans sayısı azaltılabilir veya fiyat indirimi denenebilir."})
    g = sira(yeterli(gun_t))
    if len(g) >= 2:
        oneriler.append({"tur": "bilgi", "metin": f"Haftanın en yoğun günü {GUNLER[g[-1][0]]} (%{_oran(g[-1][1].bilet, g[-1][1].kapasite)}), en sakin günü {GUNLER[g[0][0]]} (%{_oran(g[0][1].bilet, g[0][1].kapasite)})."})
    h = sira(yeterli(isi))
    if h:
        (gn, sa), t = h[-1]
        if t.bilet:
            oneriler.append({"tur": "iyi", "metin": f"En çok talep gören zaman dilimi {GUNLER[gn]} {sa} (%{_oran(t.bilet, t.kapasite)}). Bu dilime ek seans veya daha büyük salon düşünülebilir."})
    dolu_filmler = [f for f in filmler if f["seans"] >= 3]
    if dolu_filmler:
        en = max(dolu_filmler, key=lambda f: f["doluluk"])
        if en["en_iyi_saat"]:
            oneriler.append({"tur": "bilgi", "metin": f"“{en['ad']}” en yüksek ortalama dolulukta film (%{en['doluluk']}); en çok {en['en_iyi_saat']} seanslarında izleniyor."})
    return oneriler
