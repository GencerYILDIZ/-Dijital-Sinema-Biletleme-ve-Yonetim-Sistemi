import string
from datetime import timedelta

from django.db.models import Count, Min, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from core import dil
from core.api import ApiHatasi, json_govde, ok, yontem
from orders.models import Bilet, Siparis

from . import oneri as oneri_motoru
from .models import Film, Koltuk, Seans, Tur

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
SEANS_GUN_SAYISI = 6


def film_dilleri(film_idleri):
    """Her film için gelecekteki aktif seanslarda bulunan diller: {film_id: ["dublaj", "altyazi"]}"""
    sonuc = {}
    satirlar = (
        Seans.objects.gelecek().filter(film_id__in=list(film_idleri))
        .order_by().values_list("film_id", "dil").distinct()
    )
    for fid, dil in satirlar:
        sonuc.setdefault(fid, set()).add(dil)
    sira = [d for d, _ in Seans.DILLER]
    return {fid: [d for d in sira if d in diller] for fid, diller in sonuc.items()}


def dil_bilgisi(diller):
    return {"diller": diller, "dublaj_var": Seans.DUBLAJ in diller, "altyazi_var": Seans.ALTYAZI in diller}


@yontem("GET")
def filmler(request):
    """
    /api/filmler/?kategori=vizyon|yakinda&q=metin&tur=komedi&limit=8
    q; film adı, orijinal ad, tür, yönetmen ve oyuncularda aranır (canlı arama listesi için).
    """
    qs = Film.objects.exclude(vizyon_durumu=Film.ARSIV).prefetch_related("turler")
    kategori = request.GET.get("kategori")
    if kategori in (Film.VIZYONDA, Film.YAKINDA):
        qs = qs.filter(vizyon_durumu=kategori)
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(ad__icontains=q)
            | Q(orijinal_ad__icontains=q)
            | Q(turler__ad__icontains=q)
            | Q(yonetmen__icontains=q)
            | Q(oyuncular__icontains=q)
        )
    tur = request.GET.get("tur")
    if tur:
        qs = qs.filter(Q(turler__slug=tur) | Q(turler__ad__iexact=tur))
    qs = qs.distinct().annotate(
        ilk_seans=Min("seanslar__baslangic", filter=Q(seanslar__aktif=True, seanslar__baslangic__gt=timezone.now()))
    )
    try:
        limit = max(1, min(int(request.GET.get("limit", 100)), 100))
    except ValueError:
        limit = 100
    filmler_ = list(qs[:limit])
    diller = film_dilleri(f.id for f in filmler_)
    liste = []
    for f in filmler_:
        d = f.to_dict()
        d["seans_var"] = f.ilk_seans is not None
        d.update(dil_bilgisi(diller.get(f.id, [])))
        liste.append(d)
    return ok({"filmler": liste, "adet": len(liste)})


@yontem("GET")
def film_detay(request, pk):
    film = get_object_or_404(Film.objects.prefetch_related("turler"), pk=pk)
    d = film.to_dict(detay=True)
    d.update(dil_bilgisi(film_dilleri([film.id]).get(film.id, [])))
    return ok({"film": d})


@yontem("GET")
def turler(request):
    return ok({"turler": [{"ad": dil.tur_adi(t.ad), "slug": t.slug} for t in Tur.objects.all()]})


@yontem("GET")
def film_seanslari(request, pk):
    """Önümüzdeki 6 günün seansları, tarihe göre gruplu: [{tarih, gun, seanslar:[...]}, ...]"""
    film = get_object_or_404(Film, pk=pk)
    simdi = timezone.now()
    bugun = timezone.localdate()
    bitis = timezone.make_aware(timezone.datetime.combine(bugun + timedelta(days=SEANS_GUN_SAYISI), timezone.datetime.min.time()))
    seanslar = (
        Seans.objects.filter(film=film, aktif=True, baslangic__gt=simdi, baslangic__lt=bitis)
        .select_related("salon")
        .order_by("baslangic")
    )
    seanslar = list(seanslar)
    # Her seans için boş koltuk sayısı (tek sorguda)
    dolu = dict(
        Bilet.objects.dolu().filter(seans__in=seanslar).order_by().values("seans").annotate(n=Count("id")).values_list("seans", "n")
    )
    kapasite = dict(
        Koltuk.objects.filter(aktif=True, salon__in={s.salon_id for s in seanslar})
        .order_by().values("salon").annotate(n=Count("id")).values_list("salon", "n")
    )
    gunler = {}
    for i in range(SEANS_GUN_SAYISI):
        g = bugun + timedelta(days=i)
        etiket = "Bugün" if i == 0 else ("Yarın" if i == 1 else GUNLER[g.weekday()])
        gunler[g] = {"tarih": g.isoformat(), "gun": etiket, "gun_adi": GUNLER[g.weekday()],
                     "gun_kisa": GUNLER[g.weekday()][:3], "gun_no": g.day, "ay": AYLAR[g.month - 1],
                     "ay_kisa": AYLAR[g.month - 1][:3], "gosterim": g.strftime("%d.%m"), "seanslar": []}
    for s in seanslar:
        g = timezone.localtime(s.baslangic).date()
        if g in gunler:
            d = s.to_dict()
            d["kapasite"] = kapasite.get(s.salon_id, 0)
            d["bos_koltuk"] = max(0, d["kapasite"] - dolu.get(s.id, 0))
            gunler[g]["seanslar"].append(d)
    film_bilgi = {"id": film.id, "ad": film.ad, "vizyon_durumu": film.vizyon_durumu,
                  "fragman_url": film.to_dict()["fragman_url"], "dublaj": film.dublaj, "altyazi": film.altyazi}
    film_bilgi.update(dil_bilgisi(film_dilleri([film.id]).get(film.id, [])))
    return ok({"film": film_bilgi, "gunler": list(gunler.values())})


def _koltuk_durumu(k, benim_koltuklar, dolu):
    if not k.aktif:
        durum = "pasif"
    elif k.id in benim_koltuklar:
        durum = "secili"
    elif k.id in dolu:
        durum = "dolu"
    else:
        durum = "bos"
    return {"id": k.id, "kod": k.kod, "numara": k.numara, "durum": durum}


@yontem("GET")
def koltuklar(request, pk):
    """
    Koltuk haritası. Bilet penceresi açıkken ön yüz bunu 3–5 sn'de bir çağırır (polling).
    durum: "bos" | "dolu" | "secili" (bu kullanıcının bekleyen rezervasyonu) | "pasif"
    """
    seans = get_object_or_404(Seans.objects.select_related("salon", "film"), pk=pk)
    dolu = set(Bilet.objects.dolu().filter(seans=seans).values_list("koltuk_id", flat=True))
    benim_siparis = None
    if request.user.is_authenticated:
        benim_siparis = (
            Siparis.objects.filter(
                kullanici=request.user, seans=seans, durum=Siparis.BEKLEMEDE, rezervasyon_bitis__gt=timezone.now()
            )
            .values("siparis_no", "rezervasyon_bitis")
            .first()
        )

    benim_koltuklar = set()
    if benim_siparis:
        benim_koltuklar = set(
            Bilet.objects.filter(siparis__siparis_no=benim_siparis["siparis_no"], durum=Bilet.REZERVE)
            .values_list("koltuk_id", flat=True)
        )

    siralar = []
    bos_sayisi = 0
    salon = seans.salon
    koltuk_map = {(k.sira, k.numara): k for k in salon.koltuklar.all()}
    # Sıralar salonun boyutuna göre çizilir. Salon küçültüldüyse dışarıda kalan (geçmiş satış için
    # saklanan) koltuklar çizilmez; yönetici bir koltuğu sildiyse yeri boş kalır, yan koltuklar kaymaz.
    for harf in string.ascii_uppercase[: salon.sira_sayisi]:
        sira = {"sira": harf, "koltuklar": []}
        for n in range(1, salon.sira_basi_koltuk + 1):
            k = koltuk_map.get((harf, n))
            if k is None:
                sira["koltuklar"].append({"id": None, "kod": f"{harf}{n}", "numara": n, "durum": "yok"})
                continue
            sira["koltuklar"].append(_koltuk_durumu(k, benim_koltuklar, dolu))
            if sira["koltuklar"][-1]["durum"] == "bos":
                bos_sayisi += 1
        if any(x["durum"] != "yok" for x in sira["koltuklar"]):     # tamamen silinmiş sıra gösterilmez
            siralar.append(sira)

    satista = seans.aktif and seans.baslangic > timezone.now() and seans.film.vizyon_durumu == Film.VIZYONDA
    return ok(
        {
            "seans": seans.to_dict(),
            "film": seans.film.ad,
            "satista": satista,
            "siralar": siralar,
            "bos_koltuk": bos_sayisi,
            "bekleyen_siparis": {
                "siparis_no": benim_siparis["siparis_no"],
                "kalan_saniye": int((benim_siparis["rezervasyon_bitis"] - timezone.now()).total_seconds()),
            }
            if benim_siparis
            else None,
            "sunucu_zamani": timezone.now().isoformat(),
        }
    )


@yontem("GET", "POST")
def oneri(request):
    """GET: soruları döndürür. POST {mod, kitle, sure, zaman}: önerileri döndürür."""
    if request.method == "GET":
        return ok({"sorular": oneri_motoru.sorular()})
    veri = json_govde(request)
    sonuclar, hatalar = oneri_motoru.oner(
        veri.get("mod"), veri.get("kitle"), veri.get("sure") or "farketmez", veri.get("zaman") or "hafta"
    )
    if hatalar:
        raise ApiHatasi("Lütfen tüm soruları cevaplayın.", "eksik_cevap", alanlar=hatalar)
    mesaj = None if sonuclar else "Seçimlerine uyan film bulamadık. Farklı bir mod veya zaman dene!"
    return ok({"oneriler": sonuclar, "mesaj": mesaj})
