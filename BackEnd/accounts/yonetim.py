"""
Admin paneli › Kullanıcılar (sadece yetkili kullanıcı).

GET    /api/admin/kullanicilar/?q=&rol=admin|uye&durum=aktif|pasif|cevrimici|cevrimdisi
GET    /api/admin/kullanicilar/<id>/          → detay + son siparişler + destek talepleri
PATCH  /api/admin/kullanicilar/<id>/          → {ad_soyad, email, telefon, admin, aktif, email_dogrulandi, iki_fa_aktif}
DELETE /api/admin/kullanicilar/<id>/          → kullanıcıyı bağlı kayıtlarıyla siler
POST   /api/admin/kullanicilar/<id>/sifre-sifirla/  → kullanıcıya şifre sıfırlama e-postası
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from core import emails
from core.api import ApiHatasi, hata, json_govde, ok, yetkili_gerekli, yontem

User = get_user_model()


def kullaniciyi_sil(u):
    """Kullanıcıyı satış kayıtları dahil siler (kullanici_sil komutu da bunu kullanır)."""
    from orders.models import Bilet, Fatura, Siparis

    with transaction.atomic():
        Fatura.objects.filter(siparis__kullanici=u).delete()
        Bilet.objects.filter(kullanici=u).delete()
        Siparis.objects.filter(kullanici=u).delete()
        u.delete()  # kart, bildirim, doğrulama kodu ORM ile zincirleme silinir; destek talepleri kalır (kullanıcısız)


def _ozet(u, cevrimici=frozenset()):
    return {
        "id": u.id,
        "ad_soyad": u.ad_soyad,
        "kullanici_adi": u.username,
        "email": u.email,
        "telefon": u.telefon,
        "avatar": u.avatar,
        "admin": u.is_staff,
        "super": u.is_superuser,
        "aktif": u.is_active,
        "email_dogrulandi": u.email_dogrulandi,
        "iki_fa_aktif": u.iki_fa_aktif,
        "kayit_tarihi": u.date_joined.isoformat(),
        "son_giris": u.last_login.isoformat() if u.last_login else None,
        "son_gorulme": u.son_gorulme.isoformat() if u.son_gorulme else None,
        "cevrimici": u.id in cevrimici,
        "bilet_sayisi": getattr(u, "bilet_sayisi", None),
        "harcama": float(getattr(u, "harcama", None) or 0),
        "talep_sayisi": getattr(u, "talep_sayisi", None),
    }


def cevrimici_idler():
    """Son CEVRIMICI_SANIYE içinde siteyi kullanan ve o arada çıkış yapmamış aktif kullanıcılar."""
    from core.middleware import cikis_yapanlar

    sinir = timezone.now() - timedelta(seconds=settings.CEVRIMICI_SANIYE)
    idler = set(User.objects.filter(is_active=True, son_gorulme__gte=sinir).values_list("id", flat=True))
    return idler - cikis_yapanlar(idler)


def _sayili(qs):
    """Bilet, harcama ve talep sayılarını alt sorgularla ekler (birleştirme kaynaklı şişme olmaz)."""
    from django.db.models import DecimalField, F, IntegerField, OuterRef, Subquery
    from django.db.models.functions import Coalesce

    from orders.models import Bilet, Siparis
    from support.models import DestekMesaji

    def sayi(model, **filtre):
        return Coalesce(
            Subquery(
                model.objects.filter(kullanici=OuterRef("pk"), **filtre).order_by()
                .values("kullanici").annotate(n=Count("id")).values("n")[:1],
                output_field=IntegerField(),
            ),
            0,
        )

    harcama = Coalesce(
        Subquery(
            Siparis.objects.filter(kullanici=OuterRef("pk"), odeme_tarihi__isnull=False).order_by()
            .values("kullanici").annotate(t=Sum(F("tutar") - F("iade_tutari"))).values("t")[:1],
            output_field=DecimalField(max_digits=12, decimal_places=2),
        ),
        0,
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )
    return qs.annotate(
        bilet_sayisi=sayi(Bilet, durum=Bilet.SATILDI),
        harcama=harcama,
        talep_sayisi=sayi(DestekMesaji),
    )


@yontem("GET")
@yetkili_gerekli
def kullanicilar(request):
    qs = User.objects.all().order_by("-date_joined")
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(ad_soyad__icontains=q) | Q(email__icontains=q) | Q(username__icontains=q) | Q(telefon__icontains=q))
    rol = request.GET.get("rol")
    if rol == "admin":
        qs = qs.filter(is_staff=True)
    elif rol == "uye":
        qs = qs.filter(is_staff=False)
    durum = request.GET.get("durum")
    if durum == "aktif":
        qs = qs.filter(is_active=True)
    elif durum == "pasif":
        qs = qs.filter(is_active=False)
    cevrimici = cevrimici_idler()
    if durum == "cevrimici":
        qs = qs.filter(id__in=cevrimici)
    elif durum == "cevrimdisi":
        qs = qs.exclude(id__in=cevrimici)
    toplam = User.objects.count()
    return ok(
        {
            "kullanicilar": [_ozet(u, cevrimici) for u in _sayili(qs)[:300]],
            "sayilar": {
                "toplam": toplam,
                "admin": User.objects.filter(is_staff=True).count(),
                "pasif": User.objects.filter(is_active=False).count(),
                "cevrimici": len(cevrimici),
                "cevrimdisi": toplam - len(cevrimici),
                "cevrimici_dk": settings.CEVRIMICI_SANIYE // 60,
            },
        }
    )


@yontem("GET", "PATCH", "DELETE")
@yetkili_gerekli
def kullanici(request, pk):
    u = _sayili(User.objects.filter(pk=pk)).first()
    if not u:
        return hata("Kullanıcı bulunamadı.", "bulunamadi", 404)
    kendisi = u.pk == request.user.pk
    if u.is_superuser and not request.user.is_superuser and request.method != "GET":
        raise ApiHatasi("Süper yöneticiyi sadece süper yönetici değiştirebilir.", "yetki_yok", 403)

    if request.method == "GET":
        from orders.models import Siparis

        siparisler = (
            Siparis.objects.filter(kullanici=u, odeme_tarihi__isnull=False)
            .select_related("seans__film", "seans__salon").order_by("-olusturma")[:15]
        )
        d = _ozet(u, cevrimici_idler())
        d["siparisler"] = [
            {
                "siparis_no": s.siparis_no,
                "film": s.seans.film.ad,
                "seans": s.seans.baslangic.isoformat(),
                "salon": s.seans.salon.ad,
                "tutar": float(s.tutar),
                "durum": s.durum,
                "durum_metin": s.get_durum_display(),
                "tarih": s.olusturma.isoformat(),
            }
            for s in siparisler
        ]
        d["talepler"] = [
            {"id": t.id, "talep_no": t.talep_no, "konu": t.konu, "durum": t.durum, "durum_metin": t.get_durum_display(), "tarih": t.tarih.isoformat()}
            for t in u.destek_mesajlari.order_by("-tarih")[:10]
        ]
        return ok({"kullanici": d})

    if request.method == "DELETE":
        if kendisi:
            raise ApiHatasi("Kendi hesabınızı buradan silemezsiniz.", "kendisi", 409)
        if u.is_superuser:
            raise ApiHatasi("Süper yönetici silinemez.", "yetki_yok", 403)
        ad = u.ad_soyad or u.username
        kullaniciyi_sil(u)
        return ok({"mesaj": f"“{ad}” ve bağlı kayıtları silindi."})

    veri = json_govde(request)
    hatalar = {}
    if "ad_soyad" in veri:
        ad = (veri["ad_soyad"] or "").strip()[:120]
        if len(ad) < 2:
            hatalar["ad_soyad"] = "Ad soyad zorunlu."
        u.ad_soyad = ad
    if "email" in veri:
        email = (veri["email"] or "").strip().lower()
        try:
            validate_email(email)
            if User.objects.filter(email__iexact=email).exclude(pk=u.pk).exists():
                hatalar["email"] = "Bu e-posta başka bir hesapta kayıtlı."
        except ValidationError:
            hatalar["email"] = "Geçerli bir e-posta girin."
        u.email = email
    if "telefon" in veri:
        u.telefon = (veri["telefon"] or "").strip()[:20]
    if "admin" in veri:
        if kendisi and not veri["admin"]:
            raise ApiHatasi("Kendi yönetici yetkinizi kaldıramazsınız.", "kendisi", 409)
        u.is_staff = bool(veri["admin"])
    if "aktif" in veri:
        if kendisi and not veri["aktif"]:
            raise ApiHatasi("Kendi hesabınızı pasif yapamazsınız.", "kendisi", 409)
        u.is_active = bool(veri["aktif"])
    if "email_dogrulandi" in veri:
        u.email_dogrulandi = bool(veri["email_dogrulandi"])
    if "iki_fa_aktif" in veri:
        u.iki_fa_aktif = bool(veri["iki_fa_aktif"])
    if hatalar:
        raise ApiHatasi("Lütfen işaretli alanları düzeltin.", "gecersiz", alanlar=hatalar)
    u.save()
    u = _sayili(User.objects.filter(pk=u.pk)).first()
    return ok({"kullanici": _ozet(u, cevrimici_idler()), "mesaj": "Kullanıcı güncellendi."})


@yontem("POST")
@yetkili_gerekli
def sifre_sifirla(request, pk):
    u = User.objects.filter(pk=pk, is_active=True).first()
    if not u:
        return hata("Aktif kullanıcı bulunamadı.", "bulunamadi", 404)
    uid = urlsafe_base64_encode(force_bytes(u.pk))
    token = default_token_generator.make_token(u)
    link = f"{settings.DUCKCINE['SITE_URL']}/?sifre_sifirla={uid}&token={token}"
    gitti = emails.sifre_sifirlama(u, link, request)
    if not gitti:
        raise ApiHatasi("E-posta gönderilemedi. SMTP ayarlarını kontrol edin.", "eposta_hatasi", 502)
    return ok({"mesaj": f"Şifre sıfırlama bağlantısı {u.email} adresine gönderildi."})
