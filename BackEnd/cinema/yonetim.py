"""
Admin Paneli > Filmler & Seanslar için yönetim API'si (sadece yetkili kullanıcılar).

  GET    /api/admin/meta/                    salonlar, türler, etiketler, seçenekler
  GET    /api/admin/filmler/                 tüm filmler (arşiv dahil)
  POST   /api/admin/filmler/                 film ekle   (multipart: alanlar + "afis" dosyası)
  GET    /api/admin/filmler/<id>/            film detayı
  POST   /api/admin/filmler/<id>/            film güncelle (multipart; "afis_sil=1" afişi kaldırır)
  DELETE /api/admin/filmler/<id>/            film sil (satışı varsa arşive alır)
  GET    /api/admin/filmler/<id>/seanslar/   filmin seansları (?gecmis=1 geçmişleri de getirir)
  POST   /api/admin/seanslar/                seans ekle (tek veya toplu: tarih + gün sayısı + saatler + dil)
  GET    /api/admin/seanslar/?gecmis=0|1     tüm filmlerin gelecek (veya geçmiş) seansları, doluluklarıyla
  PATCH  /api/admin/seanslar/<id>/           seans güncelle (fiyat, dil, aktif, salon, tarih/saat)
  DELETE /api/admin/seanslar/<id>/           seans sil (satışı varsa satışa kapatır)
  POST   /api/admin/seanslar/toplu-sil/      toplu seans sil: {film_id, idler:[...]} veya {film_id, adet: N}
"""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from django.utils.text import slugify

from core import dil
from core.api import ApiHatasi, hata, json_govde, ok, tam_sayi, yetkili_gerekli, yontem
from orders.models import Bilet, Siparis

from . import istatistik
from .models import Etiket, Film, Koltuk, Salon, Seans, Tur, youtube_adresi

IZINLI_UZANTILAR = {".jpg", ".jpeg", ".png", ".webp"}
MAX_TOPLU_SEANS = 120


# ------------------------------------------------------------------ yardımcılar
def _resim_mi(dosya):
    """Uzantıya ve dosyanın ilk baytlarına bakarak gerçekten resim mi kontrol eder."""
    uzanti = ("." + dosya.name.rsplit(".", 1)[-1].lower()) if "." in dosya.name else ""
    if uzanti not in IZINLI_UZANTILAR:
        return False
    bas = dosya.read(12)
    dosya.seek(0)
    return (
        bas.startswith(b"\xff\xd8\xff")                       # JPEG
        or bas.startswith(b"\x89PNG\r\n\x1a\n")               # PNG
        or (bas[:4] == b"RIFF" and bas[8:12] == b"WEBP")      # WEBP
    )


def _satis_var(seanslar):
    return Bilet.objects.filter(seans__in=seanslar).exists() or Siparis.objects.filter(seans__in=seanslar).exists()


def _film_dict(f, sayilar=None):
    with dil.yonetici_verisi():                 # yönetim formu her zaman veritabanındaki Türkçe veriyi görsün
        d = f.to_dict(detay=True)
    d["konu_en"] = f.konu_en
    d["oyuncular_metin"] = f.oyuncular
    d["etiketler"] = [e.slug for e in f.etiketler.all()]
    if sayilar:
        d.update(sayilar.get(f.id, {"gelecek_seans": 0, "satilan": 0}))
    return d


def _seans_dict(s, satilan=0, kapasite=0):
    yerel = timezone.localtime(s.baslangic)
    return {
        "id": s.id,
        "film_id": s.film_id,
        "salon_id": s.salon_id,
        "salon": s.salon.ad,
        "tarih": yerel.date().isoformat(),
        "saat": yerel.strftime("%H:%M"),
        "gun": yerel.strftime("%d.%m.%Y"),
        "baslangic": s.baslangic.isoformat(),
        "fiyat": float(s.fiyat),
        "dil": s.dil,
        "dil_metin": s.get_dil_display(),
        "aktif": s.aktif,
        "gecmis": s.baslangic <= timezone.now(),
        "satilan": satilan,
        "kapasite": kapasite,
    }


def _filmi_doldur(film, veri, dosyalar):
    """Formdan gelen alanları filme yazar. Hatalı alanları sözlük olarak döndürür."""
    hatalar = {}

    def metin(alan, uzunluk):
        return (veri.get(alan) or "").strip()[:uzunluk]

    film.ad = metin("ad", 150)
    if not film.ad:
        hatalar["ad"] = "Film adı zorunlu."
    film.orijinal_ad = metin("orijinal_ad", 150)
    film.konu = (veri.get("konu") or "").strip()
    if "konu_en" in veri:
        film.konu_en = (veri.get("konu_en") or "").strip()
    film.yonetmen = metin("yonetmen", 120)
    film.oyuncular = metin("oyuncular", 400)

    try:
        film.sure_dk = int(veri.get("sure_dk") or 0)
        if not 1 <= film.sure_dk <= 600:
            raise ValueError
    except (TypeError, ValueError):
        hatalar["sure_dk"] = "Süre 1-600 dakika arasında olmalı."

    try:
        film.puan = Decimal(str(veri.get("puan") or "0").replace(",", ".")).quantize(Decimal("0.1"))
        if not 0 <= film.puan <= 10:
            raise InvalidOperation
    except InvalidOperation:
        hatalar["puan"] = "Puan 0 ile 10 arasında olmalı."

    try:
        film.yas_siniri = int(veri.get("yas_siniri") or 0)
        if film.yas_siniri not in dict(Film.YAS_SINIRLARI):
            raise ValueError
    except (TypeError, ValueError):
        hatalar["yas_siniri"] = "Geçersiz yaş sınırı."

    film.vizyon_durumu = veri.get("vizyon_durumu") or Film.VIZYONDA
    if film.vizyon_durumu not in dict(Film.DURUMLAR):
        hatalar["vizyon_durumu"] = "Geçersiz vizyon durumu."

    vt = (veri.get("vizyon_tarihi") or "").strip()
    film.vizyon_tarihi = None
    if vt:
        try:
            film.vizyon_tarihi = date.fromisoformat(vt)
        except ValueError:
            hatalar["vizyon_tarihi"] = "Tarih YYYY-AA-GG biçiminde olmalı."

    fragman = metin("fragman_url", 200)
    film.fragman_url = ""
    if fragman:
        standart = youtube_adresi(fragman)
        if standart:
            film.fragman_url = standart
        else:
            film.fragman_url = fragman
            hatalar["fragman_url"] = "Sadece YouTube video bağlantısı girin (ör. https://www.youtube.com/watch?v=...)."

    # Desteklenen diller (onay kutuları). Gönderilmezse eski değerler kalır.
    if "dublaj" in veri or "altyazi" in veri:
        evet = lambda alan: str(veri.get(alan, "")).lower() in ("1", "true", "on", "evet")
        dublaj, altyazi = evet("dublaj"), evet("altyazi")
        if not (dublaj or altyazi):
            hatalar["dublaj"] = "En az bir dil seçin: Türkçe Dublaj veya Altyazılı."
        elif film.pk:
            # Kapatılan dilde ileri tarihli seans varsa önce o seansların halledilmesi gerekir
            for dil, acik, ad in ((Seans.DUBLAJ, dublaj, "Türkçe dublaj"), (Seans.ALTYAZI, altyazi, "altyazılı")):
                n = Seans.objects.gelecek().filter(film=film, dil=dil).count() if not acik else 0
                if n:
                    hatalar["dublaj" if dil == Seans.DUBLAJ else "altyazi"] = (
                        f"Bu filmin {n} ileri tarihli {ad} seansı var. Önce o seansları silin veya dilini değiştirin."
                    )
        film.dublaj, film.altyazi = dublaj, altyazi

    afis = dosyalar.get("afis")
    if afis:
        if afis.size > settings.AFIS_MAX_BOYUT:
            hatalar["afis"] = f"Afiş en fazla {settings.AFIS_MAX_BOYUT // (1024 * 1024)} MB olabilir."
        elif not _resim_mi(afis):
            hatalar["afis"] = "Afiş JPG, PNG veya WEBP resmi olmalı."

    return hatalar


def _turleri_ayikla(veri):
    """'Aksiyon, Bilim Kurgu' → Tur nesneleri (varsa mevcut olanı, büyük/küçük harf duyarsız)."""
    turler = []
    for ad in dict.fromkeys(t.strip()[:40] for t in re.split(r"[,;]", veri.get("turler") or "") if t.strip()):
        turler.append(Tur.objects.filter(ad__iexact=ad).first() or Tur.objects.create(ad=ad))
    return turler


def _etiketleri_ayikla(veri):
    slugs = [s.strip() for s in (veri.get("etiketler") or "").split(",") if s.strip()]
    return list(Etiket.objects.filter(slug__in=slugs))


# ------------------------------------------------------------------ uçlar
@yontem("GET")
@yetkili_gerekli
def meta(request):
    kapasite = dict(
        Koltuk.objects.filter(aktif=True).order_by().values("salon").annotate(n=Count("id")).values_list("salon", "n")
    )
    return ok(
        {
            "salonlar": [{"id": s.id, "ad": s.ad, "kapasite": kapasite.get(s.id, 0)} for s in Salon.objects.filter(aktif=True)],
            "turler": list(Tur.objects.values_list("ad", flat=True)),
            "etiketler": {
                "mod": [{"slug": e.slug, "ad": e.ad} for e in Etiket.objects.filter(grup=Etiket.GRUP_MOD)],
                "kitle": [{"slug": e.slug, "ad": e.ad} for e in Etiket.objects.filter(grup=Etiket.GRUP_KITLE)],
            },
            "yas_sinirlari": [{"deger": k, "metin": v} for k, v in Film.YAS_SINIRLARI],
            "vizyon_durumlari": [{"deger": k, "metin": v} for k, v in Film.DURUMLAR],
            "afis_max_mb": settings.AFIS_MAX_BOYUT // (1024 * 1024),
        }
    )


def _film_sayilari():
    simdi = timezone.now()
    gelecek = dict(
        Seans.objects.filter(aktif=True, baslangic__gt=simdi).order_by().values("film").annotate(n=Count("id"))
        .values_list("film", "n")
    )
    satilan = dict(
        Bilet.objects.filter(durum=Bilet.SATILDI).order_by().values("seans__film").annotate(n=Count("id"))
        .values_list("seans__film", "n")
    )
    return {fid: {"gelecek_seans": gelecek.get(fid, 0), "satilan": satilan.get(fid, 0)} for fid in set(gelecek) | set(satilan)}


@yontem("GET", "POST")
@yetkili_gerekli
def filmler(request):
    if request.method == "GET":
        qs = Film.objects.prefetch_related("turler", "etiketler").order_by("vizyon_durumu", "-vizyon_tarihi", "ad")
        sayilar = _film_sayilari()
        return ok({"filmler": [_film_dict(f, sayilar) for f in qs]})
    return _film_kaydet(request, Film())


@yontem("GET", "POST", "DELETE")
@yetkili_gerekli
def film(request, pk):
    f = Film.objects.filter(pk=pk).prefetch_related("turler", "etiketler").first()
    if not f:
        return hata("Film bulunamadı.", "bulunamadi", 404)
    if request.method == "GET":
        return ok({"film": _film_dict(f, _film_sayilari())})
    if request.method == "DELETE":
        seanslar = f.seanslar.all()
        if _satis_var(seanslar):
            seanslar.update(aktif=False)
            f.vizyon_durumu = Film.ARSIV
            f.save(update_fields=["vizyon_durumu"])
            return ok({"arsivlendi": True, "mesaj": f"“{f.ad}” satılmış biletleri olduğu için silinmedi; arşive alındı ve seansları satışa kapatıldı."})
        ad = f.ad
        if f.afis:
            f.afis.delete(save=False)
        f.delete()
        return ok({"arsivlendi": False, "mesaj": f"“{ad}” silindi."})
    return _film_kaydet(request, f)


def _film_kaydet(request, f):
    veri = request.POST if request.content_type.startswith("multipart") else json_govde(request)
    hatalar = _filmi_doldur(f, veri, request.FILES)
    if hatalar:
        raise ApiHatasi("Lütfen işaretli alanları düzeltin.", "gecersiz", alanlar=hatalar)
    yeni = f.pk is None
    with transaction.atomic():
        if veri.get("afis_sil") in ("1", "true", True) and f.afis:
            f.afis.delete(save=False)
            f.afis = ""
        afis = request.FILES.get("afis")
        if afis:
            if f.afis:
                f.afis.delete(save=False)
            uzanti = afis.name.rsplit(".", 1)[-1].lower()
            f.afis.save(f"{slugify(f.ad.replace('ı', 'i')) or 'afis'}.{uzanti}", afis, save=False)
        f.save()
        if "turler" in veri:
            f.turler.set(_turleri_ayikla(veri))
        if "etiketler" in veri:
            f.etiketler.set(_etiketleri_ayikla(veri))
    f = Film.objects.prefetch_related("turler", "etiketler").get(pk=f.pk)
    return ok(
        {"film": _film_dict(f, _film_sayilari()), "mesaj": f"“{f.ad}” {'eklendi' if yeni else 'güncellendi'}."},
        201 if yeni else 200,
    )


@yontem("GET")
@yetkili_gerekli
def film_seanslari(request, pk):
    if not Film.objects.filter(pk=pk).exists():
        return hata("Film bulunamadı.", "bulunamadi", 404)
    qs = Seans.objects.filter(film_id=pk).select_related("salon").order_by("baslangic")
    if request.GET.get("gecmis") != "1":
        qs = qs.filter(baslangic__gt=timezone.now() - timedelta(hours=3))
    seanslar = list(qs)
    satilan = dict(
        Bilet.objects.filter(seans__in=seanslar, durum=Bilet.SATILDI).order_by().values("seans").annotate(n=Count("id"))
        .values_list("seans", "n")
    )
    kapasite = dict(
        Koltuk.objects.filter(aktif=True).order_by().values("salon").annotate(n=Count("id")).values_list("salon", "n")
    )
    return ok({"seanslar": [_seans_dict(s, satilan.get(s.id, 0), kapasite.get(s.salon_id, 0)) for s in seanslar]})


def _film_destekler(film, dil):
    return film.dublaj if dil == Seans.DUBLAJ else film.altyazi


def _desteklemez_mesaji(film, dil):
    ad = "Türkçe dublaj" if dil == Seans.DUBLAJ else "altyazılı"
    return f"“{film.ad}” {ad} gösterimi desteklemiyor. Film ayarlarından bu dili açabilirsiniz."


def _zaman(tarih_str, saat_str):
    try:
        t = date.fromisoformat(tarih_str)
        h, m = (int(x) for x in saat_str.strip().split(":"))
        return timezone.make_aware(datetime(t.year, t.month, t.day, h, m))
    except (ValueError, AttributeError, TypeError):
        return None


@yontem("GET", "POST")
@yetkili_gerekli
def seans_ekle(request):
    """
    GET: tüm filmlerin seans listesi (bkz. istatistik.seans_listesi).

    Tek seans:  {"film_id":1, "salon_id":2, "tarih":"2026-10-10", "saatler":["20:30"], "fiyat":200}
    Film o dili desteklemiyorsa "dil_ac": true gönderilirse dil filmde açılır ve seanslar eklenir.
    Toplu:      aynısına "gun_sayisi": 7 eklenir → 7 gün boyunca her gün tüm saatlere seans açılır.
    Çakışan veya geçmiş zamanlı seanslar atlanır ve "atlanan" listesinde nedeniyle döner.
    """
    if request.method == "GET":
        return istatistik.seans_listesi(request)
    veri = json_govde(request)
    hatalar = {}
    film = Film.objects.filter(pk=veri.get("film_id")).first()
    if not film:
        hatalar["film_id"] = "Film seçin."
    salon = Salon.objects.filter(pk=veri.get("salon_id"), aktif=True).first()
    if not salon:
        hatalar["salon_id"] = "Salon seçin."
    try:
        fiyat = Decimal(str(veri.get("fiyat")).replace(",", ".")).quantize(Decimal("0.01"))
        if fiyat < 0:
            raise InvalidOperation
    except (InvalidOperation, TypeError):
        hatalar["fiyat"] = "Geçerli bir fiyat girin."
    dil = veri.get("dil") or Seans.DUBLAJ
    dil_acilacak = False
    if dil not in dict(Seans.DILLER):
        hatalar["dil"] = "Dil seçin: Türkçe Dublaj veya Altyazılı."
    elif film and not _film_destekler(film, dil):
        # Yönetici onay verdiyse (dil_ac) filmde bu dil açılır; yoksa uyarılır
        if str(veri.get("dil_ac", "")).lower() in ("1", "true", "evet"):
            dil_acilacak = True
        else:
            hatalar["dil"] = _desteklemez_mesaji(film, dil)
    saatler = veri.get("saatler") or []
    if isinstance(saatler, str):
        saatler = [s for s in re.split(r"[,\s]+", saatler) if s]
    if not saatler:
        hatalar["saatler"] = "En az bir saat girin (ör. 14:00, 20:30)."
    try:
        gun_sayisi = max(1, min(int(veri.get("gun_sayisi") or 1), 30))
    except (TypeError, ValueError):
        gun_sayisi = 1
    try:
        bas_tarih = date.fromisoformat(veri.get("tarih") or "")
    except ValueError:
        hatalar["tarih"] = "Başlangıç tarihi seçin."
    if hatalar:
        raise ApiHatasi("Lütfen işaretli alanları düzeltin.", "gecersiz", alanlar=hatalar)
    if gun_sayisi * len(saatler) > MAX_TOPLU_SEANS:
        raise ApiHatasi(f"Tek seferde en fazla {MAX_TOPLU_SEANS} seans eklenebilir.", "cok_seans")
    if dil_acilacak:                      # diğer alanlar doğrulandıktan sonra
        setattr(film, "dublaj" if dil == Seans.DUBLAJ else "altyazi", True)
        film.save(update_fields=["dublaj", "altyazi"])

    olusan, atlanan = [], []
    simdi = timezone.now()
    for g in range(gun_sayisi):
        gun = bas_tarih + timedelta(days=g)
        for saat in saatler:
            zaman = _zaman(gun.isoformat(), saat)
            etiket = f"{gun:%d.%m.%Y} {saat}"
            if zaman is None:
                atlanan.append({"seans": etiket, "neden": "Saat SS:DD biçiminde olmalı."})
                continue
            if zaman <= simdi:
                atlanan.append({"seans": etiket, "neden": "Geçmiş bir zaman."})
                continue
            s = Seans(film=film, salon=salon, baslangic=zaman, fiyat=fiyat, dil=dil)
            try:
                s.full_clean()
            except ValidationError as e:
                atlanan.append({"seans": etiket, "neden": e.messages[0]})
                continue
            s.save()
            olusan.append(s)
    mesaj = f"{len(olusan)} seans eklendi."
    if atlanan:
        mesaj += f" {len(atlanan)} seans atlandı (çakışma veya geçmiş zaman)."
    return ok(
        {"olusan": [_seans_dict(s) for s in olusan], "atlanan": atlanan, "mesaj": mesaj},
        201 if olusan else 200,
    )


@yontem("PATCH", "DELETE")
@yetkili_gerekli
def seans(request, pk):
    s = Seans.objects.filter(pk=pk).select_related("salon", "film").first()
    if not s:
        return hata("Seans bulunamadı.", "bulunamadi", 404)
    satis = _satis_var([s])
    if request.method == "DELETE":
        if satis:
            s.aktif = False
            s.save(update_fields=["aktif"])
            return ok({"kapatildi": True, "mesaj": "Bu seansta bilet satıldığı için silinmedi; satışa kapatıldı."})
        s.delete()
        return ok({"kapatildi": False, "mesaj": "Seans silindi."})

    veri = json_govde(request)
    hatalar = {}
    if "fiyat" in veri:
        try:
            s.fiyat = Decimal(str(veri["fiyat"]).replace(",", ".")).quantize(Decimal("0.01"))
            if s.fiyat < 0:
                raise InvalidOperation
        except (InvalidOperation, TypeError):
            hatalar["fiyat"] = "Geçerli bir fiyat girin."
    if "aktif" in veri:
        s.aktif = bool(veri["aktif"])
    if "dil" in veri and veri["dil"] != s.dil:
        if veri["dil"] not in dict(Seans.DILLER):
            hatalar["dil"] = "Dil seçin: Türkçe Dublaj veya Altyazılı."
        elif not _film_destekler(s.film, veri["dil"]):
            hatalar["dil"] = _desteklemez_mesaji(s.film, veri["dil"])
        elif satis:
            raise ApiHatasi("Bilet satılmış bir seansın dili değiştirilemez; bileti alanlar bu dile göre seçim yaptı.", "satis_var", 409)
        else:
            s.dil = veri["dil"]
    zaman_degisti = any(k in veri for k in ("tarih", "saat", "salon_id"))
    if zaman_degisti:
        if satis:
            raise ApiHatasi("Bilet satılmış bir seansın tarihi, saati veya salonu değiştirilemez.", "satis_var", 409)
        yerel = timezone.localtime(s.baslangic)
        zaman = _zaman(veri.get("tarih") or yerel.date().isoformat(), veri.get("saat") or yerel.strftime("%H:%M"))
        if zaman is None:
            hatalar["saat"] = "Tarih/saat geçersiz."
        elif zaman <= timezone.now():
            hatalar["saat"] = "Seans geçmiş bir zamana alınamaz."
        else:
            s.baslangic = zaman
        if "salon_id" in veri:
            salon = Salon.objects.filter(pk=veri["salon_id"], aktif=True).first()
            if not salon:
                hatalar["salon_id"] = "Salon seçin."
            else:
                s.salon = salon
    if hatalar:
        raise ApiHatasi("Lütfen işaretli alanları düzeltin.", "gecersiz", alanlar=hatalar)
    try:
        s.full_clean()
    except ValidationError as e:
        raise ApiHatasi(" ".join(e.messages), "cakisma", 409)
    s.save()
    return ok({"seans": _seans_dict(s), "mesaj": "Seans güncellendi."})


MAX_TOPLU_SIL = 500


def _toplu_kaldir(seans_idler):
    """
    Verilen seansları kaldırır. Kurallar (müşteri mağdur olmasın diye):
      - Bileti satılmış ya da şu an ödemesi süren (rezerve) seansa dokunulmaz.
      - Geçmişte rezervasyon kaydı olup bileti satılmamış seans silinemez (kayıtlar ona bağlı),
        satışa kapatılır.
      - Hiç kaydı olmayan seans tamamen silinir.
    Seans satırları kilitlenir ki tam o anda yapılan bir rezervasyonla çakışmasın.
    """
    with transaction.atomic():
        seanslar = list(Seans.objects.select_for_update().filter(pk__in=seans_idler))
        dolu = set(Bilet.objects.dolu().filter(seans__in=seanslar).values_list("seans_id", flat=True))
        kayitli = set(Bilet.objects.filter(seans__in=seanslar).values_list("seans_id", flat=True))
        kayitli |= set(Siparis.objects.filter(seans__in=seanslar).values_list("seans_id", flat=True))
        silinecek, kapatilan, atlanan = [], 0, 0
        for s in seanslar:
            if s.id in dolu:
                atlanan += 1
            elif s.id in kayitli:
                if s.aktif:
                    s.aktif = False
                    s.save(update_fields=["aktif"])
                    kapatilan += 1
                else:
                    atlanan += 1
            else:
                silinecek.append(s.id)
        Seans.objects.filter(pk__in=silinecek).delete()
    return len(silinecek), kapatilan, atlanan


@yontem("POST")
@yetkili_gerekli
def seans_toplu_sil(request):
    """
    Bir filmin gelecek seanslarını toplu kaldırır.
      {"film_id": 3, "idler": [10, 11, 12]}   seçilen seanslar
      {"film_id": 3, "adet": 20}               en ileri tarihli 20 seans (bilet kaydı olmayanlardan)
    """
    veri = json_govde(request)
    film = Film.objects.filter(pk=veri.get("film_id")).first() if str(veri.get("film_id", "")).isdigit() else None
    if not film:
        return hata("Film bulunamadı.", "bulunamadi", 404)
    gelecek = Seans.objects.filter(film=film, baslangic__gt=timezone.now())

    if veri.get("adet") not in (None, ""):
        try:
            adet = int(veri.get("adet"))
        except (TypeError, ValueError):
            adet = 0
        if not 1 <= adet <= MAX_TOPLU_SIL:
            raise ApiHatasi(f"Silinecek seans sayısı 1 ile {MAX_TOPLU_SIL} arasında olmalı.", "gecersiz",
                            alanlar={"adet": "Geçerli bir sayı girin."})
        bos = gelecek.filter(biletler__isnull=True, siparisler__isnull=True)
        idler = list(bos.order_by("-baslangic").values_list("id", flat=True)[:adet])
        istenen = adet
    else:
        idler = veri.get("idler")
        if not isinstance(idler, list) or not idler:
            raise ApiHatasi("Silinecek seansları seçin.", "gecersiz")
        if len(idler) > MAX_TOPLU_SIL:
            raise ApiHatasi(f"Tek seferde en fazla {MAX_TOPLU_SIL} seans seçilebilir.", "gecersiz")
        try:
            idler = list(gelecek.filter(pk__in=[int(i) for i in idler]).values_list("id", flat=True))
        except (TypeError, ValueError):
            raise ApiHatasi("Seans listesi geçersiz.", "gecersiz")
        istenen = len(veri.get("idler"))

    silinen, kapatilan, atlanan = _toplu_kaldir(idler)
    parcalar = [f"{silinen} seans silindi."]
    if kapatilan:
        parcalar.append(f"{kapatilan} seansta eski rezervasyon kaydı olduğu için satışa kapatıldı.")
    if atlanan:
        parcalar.append(f"{atlanan} seansta satılmış bilet olduğu için dokunulmadı.")
    if "adet" in veri and veri.get("adet") not in (None, "") and len(idler) < istenen:
        parcalar.append(f"Silinebilecek {len(idler)} seans vardı.")
    return ok({"silinen": silinen, "kapatilan": kapatilan, "atlanan": atlanan, "mesaj": " ".join(parcalar)})
