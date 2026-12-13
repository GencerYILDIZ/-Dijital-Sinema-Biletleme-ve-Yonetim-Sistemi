"""
Salon girişi API uçları.

Kiosk (salon önündeki bilgisayar; yönetici oturumu yoktur, X-Kiosk-Anahtar başlığıyla çalışır):
  GET  /api/kiosk/durum/         anahtar geçerli mi, kiosk adı, duraklatıldı mı (ekran 10 sn'de bir sorar)
  POST /api/kiosk/dogrula/       {kod}  QR içeriği veya bilet no → onay / ret
  POST /api/kiosk/cikis/         {sifre}  kiosk başlatılırken belirlenen çıkış şifresiyle kiosku kapatır

Yönetici (Admin › Bilet Doğrulama):
  GET  /api/admin/girisler/                  canlı giriş akışı + özet (?gun=YYYY-MM-DD&sonuc=&salon=&q=)
  POST /api/admin/girisler/temizle/          {gun}  o günün kayıtlarını canlı akıştan kaldırır (arşive)
  GET  /api/admin/girisler/kaldirilan/       arşiv: kaldırılan kayıtlar (?gun=) + gün listesi + ayar
  POST /api/admin/girisler/geri-al/          {idler} veya {gun}  arşivden canlı akışa geri al
  POST /api/admin/girisler/kalici-sil/       {idler} | {gun} | {hepsi: true}  arşivdeki kayıtları kalıcı siler
  POST /api/admin/girisler/ayar/             {otomatik_sil}  kaldırılan kayıtlar 24 saat sonra kendiliğinden silinsin
  POST /api/admin/bilet-dogrula/             {kod, onayla}  görevli doğrulaması
  GET  /api/admin/kiosklar/                  kiosk cihazları
  POST /api/admin/kiosklar/                  {ad, cikis_sifresi}  yeni kiosk; anahtar ve kurulum bağlantısı yalnızca
                                             bu cevapta döner (başka cihazda açmak için bağlantı + QR)
  POST /api/admin/kiosklar/<id>/duraklat/    {durum: true/false}  geçici durdur / devam ettir
  POST /api/admin/kiosklar/<id>/kapat/       kiosku uzaktan kapatır (cihaz kiosk modundan çıkar)
  POST /api/admin/kiosklar/<id>/ac/          kapatılmış kiosku yeni kurulum bağlantısıyla yeniden açar
  DELETE /api/admin/kiosklar/<id>/           listeden siler (giriş kayıtları korunur)

Kullanıcı:
  GET  /api/biletler/<id>/qr/                biletin QR kodu (SVG)
  GET  /api/biletler/<id>/e-bilet/           biletin siparişindeki bütün koltukların QR'lı e-bilet PDF'i
"""
import functools
from datetime import date, datetime, time, timedelta

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from core.api import ApiHatasi, hata, json_govde, ok, rate_limit, yetkili_gerekli, yontem, zorunlu

from . import giris
from .models import Bilet, GirisAyari, GirisKaydi, KioskCihazi

KAYIT_LIMIT = 200
KIOSK_SIFRE_MIN = 4


def kiosk_gerekli(view):
    """X-Kiosk-Anahtar başlığındaki anahtar aktif bir kioska ait olmalı. Oturum/çerez kullanılmaz."""

    @functools.wraps(view)
    def sarmal(request, *args, **kwargs):
        cihaz = KioskCihazi.anahtarla_bul(request.headers.get("X-Kiosk-Anahtar", ""))
        if cihaz is None:
            return hata("Kiosk anahtarı geçersiz veya kiosk kapatılmış.", "kiosk_gecersiz", 401)
        simdi = timezone.now()
        if cihaz.son_kullanim is None or simdi - cihaz.son_kullanim > timedelta(seconds=30):
            KioskCihazi.objects.filter(pk=cihaz.pk).update(son_kullanim=simdi)
            cihaz.son_kullanim = simdi
        request.kiosk = cihaz
        return view(request, *args, **kwargs)

    return sarmal


# ------------------------------------------------------------------ kiosk
# Kiosk istekleri çereze değil özel başlıktaki anahtara dayanır; CSRF saldırısı bu başlığı
# ekleyemeyeceği için csrf_exempt güvenlidir.
@csrf_exempt
@yontem("GET")
@kiosk_gerekli
def kiosk_durum(request):
    k = request.kiosk
    return ok({"kiosk": {"id": k.id, "ad": k.ad, "duraklatildi": k.duraklatildi}})


@csrf_exempt
@yontem("POST")
@rate_limit("kiosk")
@kiosk_gerekli
def kiosk_dogrula(request):
    if request.kiosk.duraklatildi:
        return hata("Bu kiosk şu an hizmet dışı. Lütfen görevliye başvurun.", "kiosk_duraklatildi", 423)
    veri = json_govde(request)
    sonuc = giris.dogrula(str(veri.get("kod", ""))[:200], yontem=GirisKaydi.KIOSK, kiosk=request.kiosk)
    return ok(sonuc)


@csrf_exempt
@yontem("POST")
@rate_limit("kiosk_cikis")
@kiosk_gerekli
def kiosk_cikis(request):
    veri = json_govde(request)
    (sifre,) = zorunlu(veri, "sifre")
    if not request.kiosk.cikis_sifresi_dogru_mu(str(sifre)):
        return hata("Çıkış şifresi yanlış.", "sifre_yanlis", 403)
    request.kiosk.kapat()
    return ok({"mesaj": f"'{request.kiosk.ad}' kiosku kapatıldı."})


# ------------------------------------------------------------------ yönetici
@yontem("POST")
@yetkili_gerekli
@rate_limit("bilet_dogrula")
def admin_bilet_dogrula(request):
    veri = json_govde(request)
    (kod,) = zorunlu(veri, "kod")
    onayla = str(veri.get("onayla", "true")).lower() in ("1", "true", "evet")
    sonuc = giris.dogrula(str(kod)[:200], yontem=GirisKaydi.GOREVLI, gorevli=request.user, onayla=onayla)
    return ok(sonuc)


def _gun(deger):
    try:
        return date.fromisoformat(deger) if deger else timezone.localdate()
    except ValueError:
        return timezone.localdate()


@yontem("GET")
@yetkili_gerekli
def admin_girisler(request):
    otomatik_temizle()
    gun = _gun(request.GET.get("gun"))
    bas, bit = _gun_araligi(gun)

    gunun = GirisKaydi.objects.filter(zaman__gte=bas, zaman__lt=bit)
    qs = gunun.filter(kaldirildi=False).select_related(
        "bilet__seans__film", "bilet__seans__salon", "bilet__koltuk", "bilet__kullanici", "kiosk", "gorevli"
    )
    sonuc = request.GET.get("sonuc")
    if sonuc == "red":
        qs = qs.exclude(sonuc=GirisKaydi.ONAYLANDI)
    elif sonuc in dict(GirisKaydi.SONUCLAR):
        qs = qs.filter(sonuc=sonuc)
    salon = request.GET.get("salon")
    if salon and salon.isdigit():
        qs = qs.filter(bilet__seans__salon_id=int(salon))
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(girilen__icontains=q)
            | Q(bilet__bilet_no__icontains=q)
            | Q(bilet__kullanici__ad_soyad__icontains=q)
            | Q(bilet__kullanici__email__icontains=q)
            | Q(bilet__seans__film__ad__icontains=q)
        )

    # O günün seanslarına satılmış biletler: kaç kişi bekleniyor, kaçı girdi
    gunun_biletleri = Bilet.objects.filter(
        durum=Bilet.SATILDI, seans__baslangic__gte=bas, seans__baslangic__lt=bit
    )
    beklenen = gunun_biletleri.count()
    giren = gunun_biletleri.filter(giris_zamani__isnull=False).count()
    onay = gunun.filter(sonuc=GirisKaydi.ONAYLANDI).count()
    return ok(
        {
            "gun": gun.isoformat(),
            "kayitlar": [k.to_dict() for k in qs[:KAYIT_LIMIT]],
            "ozet": {
                "onaylanan": onay,
                "reddedilen": gunun.count() - onay,
                "beklenen": beklenen,
                "giren": giren,
                "aktif_kiosk": KioskCihazi.objects.filter(aktif=True).count(),
            },
            "son_id": gunun.order_by("-id").values_list("id", flat=True).first() or 0,
            "kaldirilan": gunun.filter(kaldirildi=True).count(),
        }
    )


def _gun_araligi(gun):
    bas = timezone.make_aware(datetime.combine(gun, time.min))
    return bas, bas + timedelta(days=1)


def otomatik_temizle():
    """Ayar açıksa, kaldırılalı süre (24 saat) dolan arşiv kayıtlarını kalıcı siler. Silinen sayıyı döndürür."""
    ayar = GirisAyari.al()
    if not ayar.otomatik_sil:
        return 0
    sinir = timezone.now() - timedelta(hours=ayar.sure_saat)
    silinen, _ = GirisKaydi.objects.filter(kaldirildi=True, kaldirma__lt=sinir).delete()
    return silinen


def _secim(veri):
    """İstekten kayıt seçimi: {idler:[...]} | {gun: "YYYY-MM-DD"} | {hepsi: true}."""
    if veri.get("hepsi") is True:
        return Q()
    if isinstance(veri.get("idler"), list) and veri["idler"]:
        try:
            return Q(pk__in=[int(i) for i in veri["idler"][:1000]])
        except (TypeError, ValueError):
            raise ApiHatasi("Geçersiz kayıt seçimi.", "gecersiz_deger")
    if veri.get("gun"):
        bas, bit = _gun_araligi(_gun(str(veri["gun"])))
        return Q(zaman__gte=bas, zaman__lt=bit)
    raise ApiHatasi("Hangi kayıtların seçildiğini belirtin.", "eksik_alan")


@yontem("POST")
@yetkili_gerekli
def admin_girisler_temizle(request):
    veri = json_govde(request)
    bas, bit = _gun_araligi(_gun(str(veri.get("gun") or "")))
    qs = GirisKaydi.objects.filter(zaman__gte=bas, zaman__lt=bit, kaldirildi=False)
    if str(veri.get("son_id", "")).isdigit():           # temizle'ye basıldığı ana kadar gelenler
        qs = qs.filter(pk__lte=int(veri["son_id"]))
    n = qs.update(kaldirildi=True, kaldirma=timezone.now())
    return ok({"kaldirilan": n, "mesaj": f"{n} kayıt canlı akıştan kaldırıldı."})


@yontem("GET")
@yetkili_gerekli
def admin_girisler_kaldirilan(request):
    silinen = otomatik_temizle()
    arsiv = GirisKaydi.objects.filter(kaldirildi=True)
    gunler = {}
    for z in arsiv.values_list("zaman", flat=True):
        g = timezone.localtime(z).date().isoformat()
        gunler[g] = gunler.get(g, 0) + 1
    qs = arsiv
    if request.GET.get("gun"):
        bas, bit = _gun_araligi(_gun(request.GET["gun"]))
        qs = qs.filter(zaman__gte=bas, zaman__lt=bit)
    qs = qs.select_related(
        "bilet__seans__film", "bilet__seans__salon", "bilet__koltuk", "bilet__kullanici", "kiosk", "gorevli"
    )
    return ok({
        "kayitlar": [k.to_dict() for k in qs[:500]],
        "gunler": [{"gun": g, "adet": n} for g, n in sorted(gunler.items(), reverse=True)],
        "toplam": arsiv.count(),
        "ayar": GirisAyari.al().to_dict(),
        "otomatik_silinen": silinen,
    })


@yontem("POST")
@yetkili_gerekli
def admin_girisler_geri_al(request):
    n = GirisKaydi.objects.filter(_secim(json_govde(request)), kaldirildi=True).update(kaldirildi=False, kaldirma=None)
    return ok({"geri_alinan": n, "mesaj": f"{n} kayıt canlı akışa geri alındı."})


@yontem("POST")
@yetkili_gerekli
def admin_girisler_kalici_sil(request):
    # Sadece arşivdeki (kaldırılmış) kayıtlar silinebilir; canlı akıştaki kayıtlar korunur
    n, _ = GirisKaydi.objects.filter(_secim(json_govde(request)), kaldirildi=True).delete()
    return ok({"silinen": n, "mesaj": f"{n} kayıt kalıcı olarak silindi."})


@yontem("GET", "POST")
@yetkili_gerekli
def admin_girisler_ayar(request):
    ayar = GirisAyari.al()
    if request.method == "POST":
        veri = json_govde(request)
        if "otomatik_sil" in veri:
            ayar.otomatik_sil = str(veri["otomatik_sil"]).lower() in ("1", "true", "evet")
            ayar.save(update_fields=["otomatik_sil"])
        otomatik_temizle()
    return ok({"ayar": ayar.to_dict()})


@yontem("GET", "POST")
@yetkili_gerekli
def admin_kiosklar(request):
    if request.method == "POST":
        veri = json_govde(request)
        ad = str(veri.get("ad") or "").strip()[:60]
        if not ad:
            return hata("Kiosk için bir ad yazın (ör. Salon önü 1).", "eksik_alan", 400, {"ad": "Bu alan zorunlu."})
        sifre = str(veri.get("cikis_sifresi") or "")
        if not (KIOSK_SIFRE_MIN <= len(sifre) <= 32):
            return hata(
                f"Çıkış şifresi en az {KIOSK_SIFRE_MIN} karakter olmalı.", "eksik_alan", 400,
                {"cikis_sifresi": f"En az {KIOSK_SIFRE_MIN} karakter."},
            )
        cihaz, anahtar = KioskCihazi.olustur(ad, request.user, sifre)
        return ok({"kiosk": cihaz.to_dict(), "anahtar": anahtar, **_kurulum(request, anahtar)}, 201)
    cihazlar = KioskCihazi.objects.filter(silindi=False).select_related("olusturan").order_by("-aktif", "-olusturma")[:50]
    return ok({"kiosklar": [c.to_dict() for c in cihazlar]})


def _kurulum(request, anahtar):
    """Başka bir cihazı kiosk yapmak için tek kullanımlık bilgi: o cihazda açılacak bağlantı ve onun QR'ı."""
    link = request.build_absolute_uri("/") + "#kiosk-kur=" + anahtar
    return {"kurulum_linki": link, "kurulum_qr": giris.qr_svg(link, 200)}


def _kiosk(pk):
    cihaz = KioskCihazi.objects.filter(pk=pk, silindi=False).first()
    if cihaz is None:
        raise ApiHatasi("Kiosk bulunamadı.", "bulunamadi", 404)
    return cihaz


@yontem("DELETE")
@yetkili_gerekli
def admin_kiosk(request, pk):
    cihaz = _kiosk(pk)
    cihaz.sil()
    return ok({"mesaj": f"'{cihaz.ad}' kiosku silindi."})


@yontem("POST")
@yetkili_gerekli
def admin_kiosk_duraklat(request, pk):
    cihaz = _kiosk(pk)
    if not cihaz.aktif:
        return hata("Kapalı kiosk duraklatılamaz; önce başlatın.", "kiosk_kapali", 409)
    durum = str(json_govde(request).get("durum", "true")).lower() in ("1", "true", "evet")
    cihaz.duraklatildi = durum
    cihaz.save(update_fields=["duraklatildi"])
    mesaj = f"'{cihaz.ad}' kiosku duraklatıldı." if durum else f"'{cihaz.ad}' kiosku yeniden çalışıyor."
    return ok({"kiosk": cihaz.to_dict(), "mesaj": mesaj})


@yontem("POST")
@yetkili_gerekli
def admin_kiosk_ac(request, pk):
    cihaz = _kiosk(pk)
    if cihaz.aktif:
        return hata("Bu kiosk zaten açık.", "kiosk_acik", 409)
    anahtar = cihaz.yeniden_ac()
    return ok({"kiosk": cihaz.to_dict(), "anahtar": anahtar, **_kurulum(request, anahtar),
               "mesaj": f"'{cihaz.ad}' kiosku başlatıldı."})


@yontem("POST")
@yetkili_gerekli
def admin_kiosk_kapat(request, pk):
    cihaz = _kiosk(pk)
    if cihaz.aktif:
        cihaz.kapat()
    return ok({"kiosk": cihaz.to_dict(), "mesaj": f"'{cihaz.ad}' kiosku kapatıldı."})


# ------------------------------------------------------------------ kullanıcı
@yontem("GET")
def bilet_ebilet(request, pk):
    if not request.user.is_authenticated:
        return hata("Bu işlem için giriş yapmalısınız.", "giris_gerekli", 401)
    filtre = Q(pk=pk, durum=Bilet.SATILDI)
    if not request.user.is_staff:
        filtre &= Q(kullanici=request.user)
    bilet = Bilet.objects.filter(filtre).select_related("siparis__seans__film", "siparis__seans__salon", "siparis__kullanici").first()
    if bilet is None:
        return hata("Bilet bulunamadı.", "bulunamadi", 404)
    from .ebilet import ebilet_pdf

    yanit = HttpResponse(ebilet_pdf(bilet.siparis), content_type="application/pdf")
    yanit["Content-Disposition"] = f'inline; filename="e-bilet-{bilet.siparis.siparis_no}.pdf"'
    return yanit


@yontem("GET")
def bilet_qr(request, pk):
    if not request.user.is_authenticated:
        return hata("Bu işlem için giriş yapmalısınız.", "giris_gerekli", 401)
    filtre = Q(pk=pk, durum=Bilet.SATILDI)
    if not request.user.is_staff:
        filtre &= Q(kullanici=request.user)
    bilet = Bilet.objects.filter(filtre).first()
    if bilet is None:
        return hata("Bilet bulunamadı.", "bulunamadi", 404)
    yanit = HttpResponse(giris.qr_svg(giris.qr_metni(bilet)), content_type="image/svg+xml")
    yanit["Cache-Control"] = "private, max-age=3600"
    return yanit
