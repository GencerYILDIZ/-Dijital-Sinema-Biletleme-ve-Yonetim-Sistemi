from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone

from core.api import ApiHatasi, giris_gerekli, hata, json_govde, ok, rate_limit, tam_sayi, yontem, zorunlu

from . import bakiye as site_bakiye
from . import legal, services
from .models import Bilet, KayitliKart, Siparis
from .payments import OdemeHatasi, SandboxSaglayici, saglayici_getir


# --- rezervasyon ---------------------------------------------------------------
@yontem("POST")
@giris_gerekli
@rate_limit("rezervasyon")
def rezervasyon(request):
    veri = json_govde(request)
    seans_id, koltuklar = zorunlu(veri, "seans_id", "koltuklar")
    siparis = services.rezervasyon_yap(request.user, tam_sayi(seans_id, "seans_id"), koltuklar)
    siparis = Siparis.objects.select_related("seans__film", "seans__salon").get(pk=siparis.pk)
    return ok({"siparis": siparis.to_dict()}, 201)


@yontem("GET", "DELETE")
@giris_gerekli
def rezervasyon_detay(request, siparis_no):
    if request.method == "DELETE":
        services.rezervasyon_iptal(request.user, siparis_no)
        return ok({"mesaj": "Rezervasyon iptal edildi, koltuklar serbest bırakıldı."})
    siparis = (
        Siparis.objects.select_related("seans__film", "seans__salon")
        .filter(kullanici=request.user, siparis_no=siparis_no)
        .first()
    )
    if not siparis:
        return hata("Sipariş bulunamadı.", "bulunamadi", 404)
    if siparis.suresi_doldu_mu:
        services.suresi_dolanlari_temizle(siparis.seans_id)
        siparis.refresh_from_db()
    return ok({"siparis": siparis.to_dict()})


# --- ödeme ---------------------------------------------------------------------
@yontem("POST")
@giris_gerekli
@rate_limit("odeme")
def odeme(request):
    siparis = services.odeme_yap(request.user, json_govde(request))
    biletler = [
        b.to_dict()
        for b in siparis.biletler.select_related("seans__film", "seans__salon", "koltuk", "siparis").order_by(
            "koltuk__sira", "koltuk__numara"
        )
    ]
    return ok(
        {
            "mesaj": "Ödeme başarılı! Biletleriniz e-posta adresinize gönderildi.",
            "siparis": siparis.to_dict(),
            "biletler": biletler,
            "fatura_no": getattr(getattr(siparis, "fatura", None), "numara", None),
            "aktif_bilet_sayisi": Bilet.objects.filter(
                kullanici=request.user, durum=Bilet.SATILDI, seans__baslangic__gt=timezone.now()
            ).count(),
            "okunmamis_bildirim": request.user.bildirimler.filter(okundu=False).count(),
        }
    )


@yontem("POST")
@giris_gerekli
@rate_limit("odeme")
def sandbox_kart_token(request):
    """
    SADECE SANDBOX: Gerçek sağlayıcıda bu adımı tarayıcıdaki sağlayıcı JS'i yapar ve
    kart bilgisi bizim sunucumuza hiç gelmez. Burada kart numarası bellekte doğrulanır,
    hiçbir yere yazılmaz; geriye tek kullanımlık bir token döner.
    """
    saglayici = saglayici_getir()
    if not isinstance(saglayici, SandboxSaglayici):
        return hata("Bu uç yalnızca sandbox modunda kullanılabilir.", "sandbox_degil", 404)
    veri = json_govde(request)
    try:
        sonuc = saglayici.kart_tokenla(
            kart_no=veri.get("kart_no", ""),
            ay=veri.get("ay"),
            yil=veri.get("yil"),
            cvv=veri.get("cvv"),
            ad_soyad=veri.get("ad_soyad", ""),
        )
    except OdemeHatasi as e:
        alanlar = e.args[0] if e.args and isinstance(e.args[0], dict) else None
        return hata("Kart bilgilerini kontrol edin.", "kart_gecersiz", 400, alanlar)
    return ok(sonuc)


# --- kayıtlı kartlar ---------------------------------------------------------
@yontem("GET", "POST")
@giris_gerekli
def kartlar(request):
    if request.method == "POST":
        # Hesap Ayarları › "Yeni Kart Ekle": ödeme yapmadan kart kaydetme
        veri = json_govde(request)
        kart_token = zorunlu(veri, "kart_token")[0]
        saglayici = saglayici_getir()
        try:
            kart = saglayici.kart_kaydet(kart_token=kart_token, alici_email=request.user.email)
        except OdemeHatasi as e:
            raise ApiHatasi(str(e), "kart_gecersiz")
        kayit = KayitliKart.objects.create(
            kullanici=request.user,
            saglayici=saglayici.ad,
            token=kart.token,
            kart_adi=(veri.get("kart_adi") or "").strip()[:50] or f"{kart.marka} kartım",
            son4=kart.son4,
            marka=kart.marka,
            son_kullanma_ay=kart.ay,
            son_kullanma_yil=kart.yil,
        )
        return ok({"kart": kayit.to_dict()}, 201)
    return ok({"kartlar": [k.to_dict() for k in request.user.kartlar.all()]})


@yontem("DELETE")
@giris_gerekli
def kart_sil(request, pk):
    kart = KayitliKart.objects.filter(pk=pk, kullanici=request.user).first()
    if not kart:
        return hata("Kart bulunamadı.", "bulunamadi", 404)
    try:
        saglayici_getir(kart.saglayici).kart_sil(token=kart.token)  # sağlayıcıdan da sil
    except OdemeHatasi:
        pass
    kart.delete()
    return ok({"mesaj": "Kart silindi."})


# --- biletler ------------------------------------------------------------------
@yontem("GET")
@giris_gerekli
def biletler(request):
    simdi = timezone.now()
    qs = (
        Bilet.objects.filter(kullanici=request.user, durum__in=[Bilet.SATILDI, Bilet.IPTAL], gizlendi=False)
        .select_related("seans__film", "seans__salon", "koltuk", "siparis__fatura")
        .order_by("seans__baslangic")
    )
    aktif, gecmis = [], []
    for b in qs:
        if b.durum == Bilet.SATILDI and b.seans.baslangic > simdi:
            aktif.append(b.to_dict())
        else:
            gecmis.append(b.to_dict())
    gecmis.reverse()
    return ok({"aktif": aktif, "gecmis": gecmis, "aktif_sayi": len(aktif)})


@yontem("DELETE")
@giris_gerekli
def gecmisi_temizle(request):
    """Geçmiş biletleri kullanıcının listesinden gizler (kayıtlar muhasebe için silinmez)."""
    simdi = timezone.now()
    n = (
        Bilet.objects.filter(kullanici=request.user, gizlendi=False)
        .filter(Q(durum=Bilet.IPTAL) | Q(durum=Bilet.SATILDI, seans__baslangic__lte=simdi))
        .update(gizlendi=True)
    )
    return ok({"gizlenen": n})


@yontem("POST")
@giris_gerekli
def bilet_iptal(request, pk):
    bilet = services.bilet_iptal(request.user, pk)
    return ok(
        {
            "mesaj": f"Biletiniz iptal edildi, {bilet.fiyat} ₺ site bakiyenize eklendi.",
            "bakiye": float(site_bakiye.bakiye(request.user)),
            "bilet": Bilet.objects.select_related("seans__film", "seans__salon", "koltuk", "siparis").get(pk=pk).to_dict(),
        }
    )


@yontem("GET")
@giris_gerekli
def fatura(request, pk):
    bilet = Bilet.objects.select_related("siparis").filter(pk=pk, kullanici=request.user).first()
    if not bilet:
        return hata("Bilet bulunamadı.", "bulunamadi", 404)
    if bilet.siparis.durum not in (Siparis.ODENDI, Siparis.IPTAL) or not bilet.siparis.odeme_tarihi:
        return hata("Bu bilet için fatura bulunmuyor.", "fatura_yok", 404)
    fat, pdf = services.fatura_olustur(bilet.siparis)
    resp = HttpResponse(pdf, content_type="application/pdf")
    indir = request.GET.get("indir") == "1"
    resp["Content-Disposition"] = f'{"attachment" if indir else "inline"}; filename="fatura-{fat.numara}.pdf"'
    return resp


# --- yasal metinler ------------------------------------------------------------
@yontem("GET")
def yasal(request, tip):
    if tip in ("kvkk", "kullanim"):
        return ok({"tip": tip, "metin": legal.genel_metin(tip)})
    if tip in ("on-bilgilendirme", "mesafeli-satis"):
        if not request.user.is_authenticated:
            return hata("Bu işlem için giriş yapmalısınız.", "giris_gerekli", 401)
        siparis = (
            Siparis.objects.select_related("seans__film", "seans__salon", "kullanici")
            .filter(kullanici=request.user, siparis_no=request.GET.get("siparis_no", ""))
            .first()
        )
        if not siparis:
            return hata("Sipariş bulunamadı.", "bulunamadi", 404)
        metin = legal.on_bilgilendirme(siparis) if tip == "on-bilgilendirme" else legal.mesafeli_satis(siparis)
        return ok({"tip": tip, "metin": metin})
    return hata("Metin bulunamadı.", "bulunamadi", 404)


# --- site bakiyesi -----------------------------------------------------------
@yontem("GET")
@giris_gerekli
def bakiye(request):
    """Kullanıcının site bakiyesi ve son hareketleri (iadeler +, harcamalar −)."""
    hareketler = request.user.bakiye_hareketleri.all()[:50]
    return ok({"bakiye": float(site_bakiye.bakiye(request.user)), "hareketler": [h.to_dict() for h in hareketler]})
