"""
Admin Paneli › Salonlar & Koltuklar (sadece yetkili kullanıcı).

  GET    /api/admin/salonlar/                 salon listesi (kapasite, gelecek seans sayısı)
  POST   /api/admin/salonlar/                 {ad, sira_sayisi, sira_basi_koltuk}  → koltuklar otomatik oluşur
  GET    /api/admin/salonlar/<id>/            salon + koltuk haritası
  PATCH  /api/admin/salonlar/<id>/            {ad, aktif, sira_sayisi, sira_basi_koltuk}
  DELETE /api/admin/salonlar/<id>/            seansı hiç olmamış salonu siler (olan salon pasif yapılır)
  POST   /api/admin/salonlar/<id>/koltuklar/  {koltuklar: [id,...], aktif: true|false}  koltuk aç/kapat
                                               {islem: "sil",  koltuklar: [id,...]}      koltuk sil
  POST   /api/admin/salonlar/<id>/duzen/      sıra/koltuk ekle-kaldır (sayıyla):
                                               {islem: "sira_ekle",     adet: 2, koltuk: 10}
                                               {islem: "sira_kaldir",   siralar: ["F"]}
                                               {islem: "koltuk_ekle",   siralar: ["A","B"], adet: 2}   (sıranın sonuna)
                                               {islem: "koltuk_kaldir", siralar: ["A","B"], adet: 2}   (sıranın sonundan)

Kurallar (müşteri mağdur olmasın diye):
  - İleri tarihli seansında bileti satılmış/ayrılmış koltuk kapatılamaz.
  - Küçültmede, dışarıda kalan koltuk hiç bilet görmemişse silinir; görmüşse pasif yapılır
    (geçmiş satış kayıtları bozulmaz). İleri tarihli bileti olan koltuk varsa küçültme reddedilir.
  - İleri tarihli aktif seansı olan salon pasif yapılamaz.
  - Silinen koltuk geri gelmez; yeri boşluk olarak kalır (yandaki koltuklar kaymaz).
    Sonda tamamen boşalan sıra/sütun salondan çıkarılır; yeni sıra eklenince sıradaki harf geri gelir.
    Koltuk eklemek sadece "Sıra / Koltuk Ekle-Kaldır" penceresinden (duzen/) yapılır.
  - Hiç bilet görmemiş koltuk tamamen silinir. Geçmiş satışı olan koltuk silinemez
    (eski bilet kayıtları ona bağlı); o yüzden kapatılır.
"""
import string

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from core.api import ApiHatasi, hata, json_govde, ok, yetkili_gerekli, yontem
from orders.models import Bilet

from .models import Koltuk, Salon, Seans

HARFLER = string.ascii_uppercase


def _gelecek_dolu_koltuklar(salon):
    """İleri tarihli seanslarda satılmış ya da şu an ayrılmış koltukların id'leri."""
    return set(
        Bilet.objects.dolu()
        .filter(seans__salon=salon, seans__baslangic__gt=timezone.now())
        .values_list("koltuk_id", flat=True)
    )


def _salon_dict(s, kapasite=None, gelecek=None):
    return {
        "id": s.id,
        "ad": s.ad,
        "aktif": s.aktif,
        "sira_sayisi": s.sira_sayisi,
        "sira_basi_koltuk": s.sira_basi_koltuk,
        "kapasite": kapasite if kapasite is not None else s.kapasite,
        "gelecek_seans": gelecek if gelecek is not None else Seans.objects.gelecek().filter(salon=s).count(),
    }


def _harita(s):
    dolu = _gelecek_dolu_koltuklar(s)
    satis_gormus = set(Bilet.objects.filter(koltuk__salon=s).values_list("koltuk_id", flat=True).distinct())
    siralar = []
    koltuklar = {(k.sira, k.numara): k for k in s.koltuklar.all()}
    for harf in HARFLER[: s.sira_sayisi]:
        sira = []
        for n in range(1, s.sira_basi_koltuk + 1):
            k = koltuklar.get((harf, n))
            if not k:
                # Silinmiş koltuğun yeri: haritada boşluk olarak durur (yandaki koltuklar kaymasın diye)
                sira.append({"id": None, "kod": f"{harf}{n}", "numara": n, "yok": True})
                continue
            sira.append({
                "id": k.id, "kod": k.kod, "numara": n, "aktif": k.aktif,
                "gelecek_bilet": k.id in dolu, "satis_gormus": k.id in satis_gormus,
            })
        if any(not x.get("yok") for x in sira):           # bütün koltukları silinmiş sıra gösterilmez
            siralar.append({"sira": harf, "koltuklar": sira})
    return siralar


def _sayi(veri, alan, alt, ust, hatalar, ad):
    try:
        v = int(veri.get(alan))
        if not alt <= v <= ust:
            raise ValueError
        return v
    except (TypeError, ValueError):
        hatalar[alan] = f"{ad} {alt}–{ust} arasında olmalı."
        return None


@yontem("GET", "POST")
@yetkili_gerekli
def salonlar(request):
    if request.method == "POST":
        veri = json_govde(request)
        hatalar = {}
        ad = (veri.get("ad") or "").strip()[:50]
        if not ad:
            hatalar["ad"] = "Salon adı zorunlu."
        elif Salon.objects.filter(ad__iexact=ad).exists():
            hatalar["ad"] = "Bu adda bir salon zaten var."
        sira = _sayi(veri, "sira_sayisi", 1, 26, hatalar, "Sıra sayısı")
        kol = _sayi(veri, "sira_basi_koltuk", 1, 40, hatalar, "Sıra başına koltuk")
        if hatalar:
            raise ApiHatasi("Lütfen işaretli alanları düzeltin.", "gecersiz", alanlar=hatalar)
        s = Salon.objects.create(ad=ad, sira_sayisi=sira, sira_basi_koltuk=kol)   # save() koltukları oluşturur
        return ok({"salon": _salon_dict(s), "mesaj": f"“{s.ad}” eklendi ({s.kapasite} koltuk)."}, 201)

    kapasite = dict(Koltuk.objects.filter(aktif=True).order_by().values("salon").annotate(n=Count("id")).values_list("salon", "n"))
    gelecek = dict(
        Seans.objects.gelecek().order_by().values("salon").annotate(n=Count("id")).values_list("salon", "n")
    )
    return ok({"salonlar": [_salon_dict(s, kapasite.get(s.id, 0), gelecek.get(s.id, 0)) for s in Salon.objects.order_by("-aktif", "ad")]})


@yontem("GET", "PATCH", "DELETE")
@yetkili_gerekli
def salon(request, pk):
    s = Salon.objects.filter(pk=pk).first()
    if not s:
        return hata("Salon bulunamadı.", "bulunamadi", 404)

    if request.method == "GET":
        # Eski sürümde sonda boş kalmış sıra/sütun varsa temizlenir (sonraki "Sıra ekle" doğru harften başlasın)
        _kenarlari_kirp(s)
        return ok({"salon": _salon_dict(s), "siralar": _harita(s)})

    if request.method == "DELETE":
        if Seans.objects.filter(salon=s).exists():
            if Seans.objects.gelecek().filter(salon=s).exists():
                raise ApiHatasi("Bu salonda ileri tarihli seanslar var. Önce seansları silin veya başka salona taşıyın.", "seans_var", 409)
            s.aktif = False
            s.save(update_fields=["aktif"])
            return ok({"pasif": True, "mesaj": f"“{s.ad}” geçmiş seans kayıtları olduğu için silinmedi; pasif yapıldı."})
        ad = s.ad
        s.delete()
        return ok({"pasif": False, "mesaj": f"“{ad}” silindi."})

    veri = json_govde(request)
    hatalar = {}
    if "ad" in veri:
        ad = (veri.get("ad") or "").strip()[:50]
        if not ad:
            hatalar["ad"] = "Salon adı zorunlu."
        elif Salon.objects.filter(ad__iexact=ad).exclude(pk=s.pk).exists():
            hatalar["ad"] = "Bu adda bir salon zaten var."
        else:
            s.ad = ad
    yeni_sira = _sayi(veri, "sira_sayisi", 1, 26, hatalar, "Sıra sayısı") if "sira_sayisi" in veri else s.sira_sayisi
    yeni_kol = _sayi(veri, "sira_basi_koltuk", 1, 40, hatalar, "Sıra başına koltuk") if "sira_basi_koltuk" in veri else s.sira_basi_koltuk
    if "aktif" in veri and not veri["aktif"] and s.aktif:
        n = Seans.objects.gelecek().filter(salon=s).count()
        if n:
            raise ApiHatasi(f"Bu salonda {n} ileri tarihli seans var; pasif yapmadan önce seansları silin veya taşıyın.", "seans_var", 409)
    if hatalar:
        raise ApiHatasi("Lütfen işaretli alanları düzeltin.", "gecersiz", alanlar=hatalar)

    silinen = pasif = 0
    with transaction.atomic():
        if yeni_sira is not None and yeni_kol is not None and (yeni_sira < s.sira_sayisi or yeni_kol < s.sira_basi_koltuk):
            disari = [
                k for k in s.koltuklar.all()
                if HARFLER.index(k.sira) >= yeni_sira or k.numara > yeni_kol
            ]
            dolu = _gelecek_dolu_koltuklar(s)
            engel = sorted(k.kod for k in disari if k.id in dolu)
            if engel:
                raise ApiHatasi(
                    f"Küçültülemez: dışarıda kalacak {', '.join(engel[:8])}{'…' if len(engel) > 8 else ''} koltuklarında ileri tarihli bilet var.",
                    "bilet_var", 409,
                )
            gormus = set(Bilet.objects.filter(koltuk__in=disari).values_list("koltuk_id", flat=True))
            sil = [k.id for k in disari if k.id not in gormus]
            silinen = Koltuk.objects.filter(id__in=sil).delete()[0]
            pasif = Koltuk.objects.filter(id__in=gormus).update(aktif=False)
        if yeni_sira is not None:
            s.sira_sayisi = yeni_sira
        if yeni_kol is not None:
            s.sira_basi_koltuk = yeni_kol
        if "aktif" in veri:
            s.aktif = bool(veri["aktif"])
        try:
            s.save()   # büyütmede eksik koltuklar burada oluşur
        except IntegrityError:
            raise ApiHatasi("Bu adda bir salon zaten var.", "gecersiz", alanlar={"ad": "Kullanımda."})
    mesaj = "Salon güncellendi."
    if silinen or pasif:
        mesaj += f" {silinen} koltuk kaldırıldı" + (f", geçmiş satışı olan {pasif} koltuk pasif yapıldı" if pasif else "") + "."
    return ok({"salon": _salon_dict(s), "siralar": _harita(s), "mesaj": mesaj})


@yontem("POST")
@yetkili_gerekli
def salon_koltuklar(request, pk):
    s = Salon.objects.filter(pk=pk).first()
    if not s:
        return hata("Salon bulunamadı.", "bulunamadi", 404)
    veri = json_govde(request)
    islem = veri.get("islem")
    try:
        idler = {int(i) for i in veri.get("koltuklar") or []}
    except (TypeError, ValueError):
        raise ApiHatasi("Koltuk listesi geçersiz.", "gecersiz")
    if not idler:
        raise ApiHatasi("Koltuk seçin.", "koltuk_yok")
    if islem == "sil":
        return _koltuk_sil(s, idler)
    aktif = bool(veri.get("aktif"))
    koltuklar = list(s.koltuklar.filter(id__in=idler))
    atlanan = []
    if not aktif:
        dolu = _gelecek_dolu_koltuklar(s)
        atlanan = sorted(k.kod for k in koltuklar if k.id in dolu)
        koltuklar = [k for k in koltuklar if k.id not in dolu]
    n = Koltuk.objects.filter(id__in=[k.id for k in koltuklar]).update(aktif=aktif)
    mesaj = f"{n} koltuk {'açıldı' if aktif else 'kapatıldı'}."
    if atlanan:
        mesaj += f" İleri tarihli bileti olduğu için kapatılmayanlar: {', '.join(atlanan)}."
    return ok({"salon": _salon_dict(s), "siralar": _harita(s), "mesaj": mesaj, "atlanan": atlanan})


def _koltuk_sil(s, idler):
    koltuklar = list(s.koltuklar.filter(id__in=idler))
    if len(koltuklar) >= len(_izgaradaki(s)):
        raise ApiHatasi("Salonun bütün koltukları silinemez. Salonu tamamen kaldırmak için “Salonu sil”i kullanın.", "gecersiz")
    dolu = _gelecek_dolu_koltuklar(s)
    atlanan = sorted((k.kod for k in koltuklar if k.id in dolu), key=_sirala)
    koltuklar = [k for k in koltuklar if k.id not in dolu]
    gormus = set(Bilet.objects.filter(koltuk__in=koltuklar).values_list("koltuk_id", flat=True))
    with transaction.atomic():
        silinen = Koltuk.objects.filter(id__in=[k.id for k in koltuklar if k.id not in gormus]).delete()[0]
        kapatilan = Koltuk.objects.filter(id__in=gormus).update(aktif=False)
        _kenarlari_kirp(s)                                 # sonda boşalan sıra/sütun salondan çıkar
    mesaj = f"{silinen} koltuk silindi."
    if kapatilan:
        mesaj += f" Geçmiş satış kaydı olan {kapatilan} koltuk silinemedi, kapatıldı."
    if atlanan:
        mesaj += f" İleri tarihli bileti olduğu için dokunulmayanlar: {', '.join(atlanan)}."
    return ok({"salon": _salon_dict(s), "siralar": _harita(s), "mesaj": mesaj, "atlanan": atlanan})


def _sirala(kod):
    return (kod[0], int(kod[1:]))


# ------------------------------------------------------------------ sayıyla sıra / koltuk düzenleme
MAKS_SIRA, MAKS_KOLTUK = 26, 40


def _izgaradaki(s):
    """Salonun şu anki boyutu içinde kalan koltuklar (küçültmeden kalan gizli koltuklar hariç)."""
    siralar = HARFLER[: s.sira_sayisi]
    return [k for k in s.koltuklar.all() if k.sira in siralar and k.numara <= s.sira_basi_koltuk]


def _secili_siralar(s, veri):
    siralar = veri.get("siralar")
    gecerli = HARFLER[: s.sira_sayisi]
    if not isinstance(siralar, list) or not siralar:
        raise ApiHatasi("En az bir sıra seçin.", "gecersiz", alanlar={"siralar": "Sıra seçin."})
    secim = sorted({str(x).strip().upper() for x in siralar})
    yanlis = [x for x in secim if len(x) != 1 or x not in gecerli]
    if yanlis:
        raise ApiHatasi(f"Bu salonda olmayan sıra: {', '.join(yanlis)}.", "gecersiz")
    return secim


def _adet(veri, alan, ust, ad):
    hatalar = {}
    v = _sayi(veri, alan, 1, ust, hatalar, ad)
    if hatalar:
        raise ApiHatasi(hatalar[alan], "gecersiz", alanlar=hatalar)
    return v


def _boyut_yaz(s, sira, kol):
    """Boyutu save() çağırmadan yazar; save() yeni alana otomatik koltuk koyardı, burada istemiyoruz."""
    Salon.objects.filter(pk=s.pk).update(sira_sayisi=sira, sira_basi_koltuk=kol)
    s.sira_sayisi, s.sira_basi_koltuk = sira, kol


def _koltuk_koy(s, yerler):
    """(sira, numara) yerlerine koltuk koyar. Yerde eski (gizlenmiş) koltuk varsa onu yeniden açar."""
    mevcut = {(k.sira, k.numara): k for k in s.koltuklar.all()}
    yeni, ac = [], []
    for y in yerler:
        if y in mevcut:
            ac.append(mevcut[y].id)
        else:
            yeni.append(Koltuk(salon=s, sira=y[0], numara=y[1]))
    Koltuk.objects.bulk_create(yeni)
    Koltuk.objects.filter(id__in=ac).update(aktif=True)
    return len(yeni) + len(ac)


def _kaldir(s, koltuklar):
    """Koltukları kaldırır. İleri tarihli bileti olan varsa hiçbirine dokunmadan reddeder."""
    dolu = _gelecek_dolu_koltuklar(s)
    engel = sorted((k.kod for k in koltuklar if k.id in dolu), key=_sirala)
    if engel:
        raise ApiHatasi(
            f"Yapılamadı: {', '.join(engel[:8])}{'…' if len(engel) > 8 else ''} koltuklarında ileri tarihli bilet var.",
            "bilet_var", 409,
        )
    gormus = set(Bilet.objects.filter(koltuk__in=koltuklar).values_list("koltuk_id", flat=True))
    silinen = Koltuk.objects.filter(id__in=[k.id for k in koltuklar if k.id not in gormus]).delete()[0]
    kapatilan = Koltuk.objects.filter(id__in=gormus).update(aktif=False)
    return silinen, kapatilan


def _kenarlari_kirp(s):
    """Sonda tamamen boş kalan sıra ve sütunları salondan çıkarır."""
    kalan = _izgaradaki(s)
    if not kalan:
        return
    sira = max(HARFLER.index(k.sira) for k in kalan) + 1
    kol = max(k.numara for k in kalan)
    if (sira, kol) != (s.sira_sayisi, s.sira_basi_koltuk):
        _boyut_yaz(s, sira, kol)


@yontem("POST")
@yetkili_gerekli
def salon_duzen(request, pk):
    s = Salon.objects.filter(pk=pk).first()
    if not s:
        return hata("Salon bulunamadı.", "bulunamadi", 404)
    veri = json_govde(request)
    islem = veri.get("islem")

    with transaction.atomic():
        if islem == "sira_ekle":
            bos = MAKS_SIRA - s.sira_sayisi
            if bos <= 0:
                raise ApiHatasi(f"Salonda en fazla {MAKS_SIRA} sıra (A–Z) olabilir.", "gecersiz")
            adet = _adet(veri, "adet", bos, "Eklenecek sıra sayısı")
            kol = _adet(veri, "koltuk", MAKS_KOLTUK, "Sıra başına koltuk")
            harfler = HARFLER[s.sira_sayisi: s.sira_sayisi + adet]
            _boyut_yaz(s, s.sira_sayisi + adet, max(s.sira_basi_koltuk, kol))
            n = _koltuk_koy(s, [(h, i) for h in harfler for i in range(1, kol + 1)])
            mesaj = f"{', '.join(harfler)} sıra{'ları' if adet > 1 else 'sı'} eklendi ({n} koltuk)."

        elif islem == "koltuk_ekle":
            siralar = _secili_siralar(s, veri)
            adet = _adet(veri, "adet", MAKS_KOLTUK, "Eklenecek koltuk sayısı")
            izgara = _izgaradaki(s)
            yerler, en_son = [], s.sira_basi_koltuk
            for h in siralar:
                son = max((k.numara for k in izgara if k.sira == h), default=0)
                if son + adet > MAKS_KOLTUK:
                    raise ApiHatasi(f"{h} sırasına {adet} koltuk eklenemez; bir sırada en fazla {MAKS_KOLTUK} koltuk olabilir.", "gecersiz")
                yerler += [(h, n) for n in range(son + 1, son + adet + 1)]
                en_son = max(en_son, son + adet)
            _boyut_yaz(s, s.sira_sayisi, en_son)
            n = _koltuk_koy(s, yerler)
            mesaj = f"{', '.join(siralar)} sıra{'larının' if len(siralar) > 1 else 'sının'} sonuna toplam {n} koltuk eklendi."

        elif islem in ("sira_kaldir", "koltuk_kaldir"):
            siralar = _secili_siralar(s, veri)
            izgara = _izgaradaki(s)
            if islem == "sira_kaldir":
                hedef = [k for k in izgara if k.sira in siralar]
            else:
                adet = _adet(veri, "adet", MAKS_KOLTUK, "Kaldırılacak koltuk sayısı")
                hedef = []
                for h in siralar:
                    hedef += sorted((k for k in izgara if k.sira == h), key=lambda k: k.numara)[-adet:]
            if not hedef:
                raise ApiHatasi("Seçilen sıralarda kaldırılacak koltuk yok.", "koltuk_yok")
            if len(hedef) == len(izgara):
                raise ApiHatasi("Salonun bütün koltukları kaldırılamaz. Salonu tamamen kaldırmak için “Salonu sil”i kullanın.", "gecersiz")
            silinen, kapatilan = _kaldir(s, hedef)
            _kenarlari_kirp(s)
            mesaj = f"{silinen} koltuk kaldırıldı."
            if kapatilan:
                mesaj += f" Geçmiş satış kaydı olan {kapatilan} koltuk silinemedi, kapatıldı."
        else:
            raise ApiHatasi("Geçersiz işlem.", "gecersiz")

    s.refresh_from_db()
    return ok({"salon": _salon_dict(s), "siralar": _harita(s), "mesaj": mesaj})
