"""
Üyelik API'si: kayıt + e-posta doğrulama, giriş + 2FA, çıkış, profil, şifre işlemleri,
bildirimler. Oturum Django session çerezinde tutulur; tarayıcıda kullanıcı bilgisi saklanmaz.
"""
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.csrf import ensure_csrf_cookie

from core import emails
from core.api import (
    ApiHatasi,
    giris_gerekli,
    hata,
    json_govde,
    ok,
    rate_limit,
    tam_sayi,
    yontem,
    zorunlu,
)

from .models import Bildirim, DogrulamaKodu, Kullanici

User = get_user_model()

OTURUM_BEKLEYEN = "bekleyen_kullanici"  # {"id":..., "amac": "kayit"|"giris", "hatirla": bool}


# --- yardımcılar -------------------------------------------------------------
def kullanici_dict(u):
    from orders.bakiye import bakiye
    from orders.models import Bilet

    aktif_bilet = (
        Bilet.objects.filter(kullanici=u, durum=Bilet.SATILDI, seans__baslangic__gt=timezone.now()).count()
    )
    return {
        "id": u.id,
        "kullanici_adi": u.username,
        "ad_soyad": u.ad_soyad,
        "email": u.email,
        "avatar": u.avatar,
        "telefon": u.telefon,
        "rol": u.rol,
        "admin": u.is_staff,
        "iki_fa_aktif": u.iki_fa_aktif,
        "email_dogrulandi": u.email_dogrulandi,
        "aktif_bilet_sayisi": aktif_bilet,
        "okunmamis_bildirim": u.bildirimler.filter(okundu=False).count(),
        "bakiye": float(bakiye(u)),
    }


def _sifre_kontrol(sifre, sifre_tekrar, kullanici=None, alan="sifre"):
    if sifre != sifre_tekrar:
        raise ApiHatasi("Şifreler eşleşmiyor.", "sifre_eslesmiyor", alanlar={f"{alan}_tekrar": "Şifreler eşleşmiyor."})
    try:
        validate_password(sifre, kullanici)
    except ValidationError as e:
        raise ApiHatasi(" ".join(e.messages), "zayif_sifre", alanlar={alan: e.messages})


def _kullanici_adi_uret(email):
    taban = "".join(c for c in email.split("@")[0] if c.isalnum() or c in "._-")[:20] or "uye"
    aday, i = taban, 1
    while User.objects.filter(username__iexact=aday).exists():
        i += 1
        aday = f"{taban}{i}"
    return aday


def _bekleyen_baslat(request, kullanici, amac, hatirla=False):
    """Kodu üretir ve amaca göre AYRI e-postayla gönderir. E-posta gittiyse True döner."""
    kod = DogrulamaKodu.olustur(kullanici, amac)
    if amac == DogrulamaKodu.AMAC_KAYIT:
        gitti = emails.dogrulama_kodu(kullanici, kod, request)
    else:
        gitti = emails.giris_kodu(kullanici, kod, request)
    request.session[OTURUM_BEKLEYEN] = {"id": kullanici.id, "amac": amac, "hatirla": bool(hatirla)}
    return gitti


EMAIL_HATA_MESAJI = (
    "Kod e-posta adresinize gönderilemedi. Birkaç dakika sonra 'Kodu tekrar gönder'e basın; "
    "sorun sürerse site yöneticisine bildirin."
)


def _kod_yaniti(veri, gitti, durum=200):
    veri["email_gonderildi"] = gitti
    if not gitti:
        veri["uyari"] = EMAIL_HATA_MESAJI
    return ok(veri, durum)


def _girisi_tamamla(request, kullanici, hatirla):
    request.session.pop(OTURUM_BEKLEYEN, None)
    login(request, kullanici, backend="accounts.backends.EmailVeyaKullaniciAdiBackend")
    # "Beni hatırla" yoksa oturum tarayıcı kapanınca biter
    request.session.set_expiry(None if hatirla else 0)
    return ok({"kullanici": kullanici_dict(kullanici)})


def _bekleyen_getir(request, amac):
    bekleyen = request.session.get(OTURUM_BEKLEYEN)
    if not bekleyen or bekleyen.get("amac") != amac:
        raise ApiHatasi("Doğrulama oturumu bulunamadı. Lütfen tekrar giriş yapın.", "oturum_yok", 400)
    try:
        return User.objects.get(pk=bekleyen["id"], is_active=True), bekleyen
    except User.DoesNotExist:
        request.session.pop(OTURUM_BEKLEYEN, None)
        raise ApiHatasi("Kullanıcı bulunamadı.", "oturum_yok", 400)


# --- uçlar ------------------------------------------------------------------
@ensure_csrf_cookie
@yontem("GET")
def csrf(request):
    """Ön yüz açılışta çağırır; csrftoken çerezi set edilir."""
    return ok()


@yontem("POST")
@rate_limit("kayit")
def kayit(request):
    veri = json_govde(request)
    ad_soyad, email, sifre, sifre_tekrar = zorunlu(veri, "ad_soyad", "email", "sifre", "sifre_tekrar")
    email = email.strip().lower()
    ad_soyad = ad_soyad.strip()[:120]

    try:
        validate_email(email)
    except ValidationError:
        raise ApiHatasi("Geçerli bir e-posta adresi girin.", "gecersiz_email", alanlar={"email": "Geçersiz e-posta."})
    if not veri.get("kvkk_onay") or not veri.get("sozlesme_onay"):
        raise ApiHatasi(
            "Devam etmek için KVKK aydınlatma metnini ve kullanım sözleşmesini onaylamalısınız.",
            "onay_gerekli",
            alanlar={"kvkk_onay": "Zorunlu", "sozlesme_onay": "Zorunlu"},
        )
    if User.objects.filter(email__iexact=email).exists():
        raise ApiHatasi("Bu e-posta ile kayıtlı bir hesap zaten var.", "email_kayitli", 409, {"email": "Kayıtlı."})

    kullanici_adi = (veri.get("kullanici_adi") or "").strip()
    if kullanici_adi:
        if User.objects.filter(username__iexact=kullanici_adi).exists():
            raise ApiHatasi("Bu kullanıcı adı alınmış.", "kullanici_adi_kayitli", 409, {"kullanici_adi": "Alınmış."})
    else:
        kullanici_adi = _kullanici_adi_uret(email)

    aday = User(username=kullanici_adi, email=email, ad_soyad=ad_soyad)
    _sifre_kontrol(sifre, sifre_tekrar, aday)
    aday.set_password(sifre)
    simdi = timezone.now()
    aday.kvkk_onay_tarihi = simdi
    aday.sozlesme_onay_tarihi = simdi
    try:
        aday.save()
    except IntegrityError:
        raise ApiHatasi("Bu e-posta veya kullanıcı adı zaten kayıtlı.", "kayitli", 409)

    gitti = _bekleyen_baslat(request, aday, DogrulamaKodu.AMAC_KAYIT, hatirla=True)
    return _kod_yaniti({"dogrulama_gerekli": True, "email": email, "mesaj": "E-postanıza 6 haneli doğrulama kodu gönderdik."}, gitti, 201)


@yontem("POST")
@rate_limit("kod")
def email_dogrula(request):
    kod = zorunlu(json_govde(request), "kod")[0]
    kullanici, bekleyen = _bekleyen_getir(request, DogrulamaKodu.AMAC_KAYIT)
    basarili, mesaj = DogrulamaKodu.dogrula(kullanici, DogrulamaKodu.AMAC_KAYIT, kod)
    if not basarili:
        return hata(mesaj, "kod_hatali", 400, {"kod": mesaj})
    kullanici.email_dogrulandi = True
    kullanici.save(update_fields=["email_dogrulandi"])
    emails.hos_geldin(kullanici)
    Bildirim.gonder(kullanici, "Hoş geldin! 🦆", "Hesabın oluşturuldu. İyi seyirler!", "sistem")
    return _girisi_tamamla(request, kullanici, bekleyen.get("hatirla", True))


@yontem("POST")
@rate_limit("giris")
def giris(request):
    veri = json_govde(request)
    kimlik = veri.get("kimlik") or veri.get("email") or veri.get("kullanici_adi")
    sifre = veri.get("sifre")
    if not kimlik or not sifre:
        raise ApiHatasi("E-posta/kullanıcı adı ve şifre zorunlu.", "eksik_alan")
    hatirla = bool(veri.get("beni_hatirla"))

    kullanici = authenticate(request, username=kimlik, password=sifre)
    if kullanici is None:
        return hata("E-posta/kullanıcı adı veya şifre hatalı.", "giris_hatali", 401)

    if not kullanici.email_dogrulandi:
        gitti = _bekleyen_baslat(request, kullanici, DogrulamaKodu.AMAC_KAYIT, hatirla)
        return _kod_yaniti({"dogrulama_gerekli": True, "email": kullanici.email, "mesaj": "E-postanızı doğrulamanız gerekiyor. Yeni kod gönderdik."}, gitti)

    if kullanici.iki_fa_aktif:
        gitti = _bekleyen_baslat(request, kullanici, DogrulamaKodu.AMAC_GIRIS, hatirla)
        return _kod_yaniti({"iki_fa_gerekli": True, "email": _maskele(kullanici.email), "mesaj": "E-postanıza giriş kodu gönderdik."}, gitti)

    return _girisi_tamamla(request, kullanici, hatirla)


def _maskele(email):
    ad, _, alan = email.partition("@")
    return (ad[:2] + "***@" + alan) if alan else email


@yontem("POST")
@rate_limit("kod")
def iki_fa(request):
    kod = zorunlu(json_govde(request), "kod")[0]
    kullanici, bekleyen = _bekleyen_getir(request, DogrulamaKodu.AMAC_GIRIS)
    basarili, mesaj = DogrulamaKodu.dogrula(kullanici, DogrulamaKodu.AMAC_GIRIS, kod)
    if not basarili:
        return hata(mesaj, "kod_hatali", 400, {"kod": mesaj})
    return _girisi_tamamla(request, kullanici, bekleyen.get("hatirla", False))


@yontem("POST")
@rate_limit("kod_gonder")
def kod_tekrar(request):
    bekleyen = request.session.get(OTURUM_BEKLEYEN)
    if not bekleyen:
        raise ApiHatasi("Doğrulama oturumu bulunamadı. Lütfen tekrar giriş yapın.", "oturum_yok")
    kullanici, _ = _bekleyen_getir(request, bekleyen["amac"])
    gitti = _bekleyen_baslat(request, kullanici, bekleyen["amac"], bekleyen.get("hatirla", False))
    if not gitti:
        return hata(EMAIL_HATA_MESAJI, "email_gonderilemedi", 503)
    return ok({"mesaj": "Yeni kod gönderildi."})


@yontem("POST")
def cikis(request):
    if request.user.is_authenticated:
        # Çıkış yapan kullanıcı hemen çevrimdışı görünsün (son görülme zamanı gerçek kalır)
        from core.middleware import cikis_isaretle
        cikis_isaretle(request.user.pk)
    logout(request)
    return ok()


@ensure_csrf_cookie
@yontem("GET")
def ben(request):
    if not request.user.is_authenticated:
        return ok({"giris_yapti": False, "kullanici": None})
    return ok({"giris_yapti": True, "kullanici": kullanici_dict(request.user)})


@yontem("POST", "PATCH")
@giris_gerekli
def profil(request):
    veri = json_govde(request)
    u = request.user
    alanlar = {}
    if "ad_soyad" in veri:
        ad = (veri["ad_soyad"] or "").strip()
        if not ad:
            alanlar["ad_soyad"] = "Boş olamaz."
        u.ad_soyad = ad[:120]
    if "avatar" in veri:
        if veri["avatar"] not in dict(Kullanici.AVATARLAR):
            alanlar["avatar"] = "Geçersiz avatar."
        u.avatar = veri["avatar"]
    if "telefon" in veri:
        u.telefon = (veri["telefon"] or "").strip()[:20]
    if "kullanici_adi" in veri:
        ka = (veri["kullanici_adi"] or "").strip()
        if not ka or User.objects.filter(username__iexact=ka).exclude(pk=u.pk).exists():
            alanlar["kullanici_adi"] = "Kullanıcı adı boş veya alınmış."
        u.username = ka[:150]
    if alanlar:
        raise ApiHatasi("Lütfen hatalı alanları düzeltin.", "gecersiz", alanlar=alanlar)
    u.save()
    return ok({"kullanici": kullanici_dict(u)})


@yontem("POST")
@giris_gerekli
@rate_limit("giris")
def sifre_degistir(request):
    eski, yeni, yeni_tekrar = zorunlu(json_govde(request), "eski_sifre", "yeni_sifre", "yeni_sifre_tekrar")
    u = request.user
    if not u.check_password(eski):
        raise ApiHatasi("Mevcut şifre hatalı.", "sifre_hatali", alanlar={"eski_sifre": "Hatalı."})
    _sifre_kontrol(yeni, yeni_tekrar, u, alan="yeni_sifre")
    u.set_password(yeni)
    u.save()
    update_session_auth_hash(request, u)  # diğer oturumlar kapanır, bu oturum açık kalır
    Bildirim.gonder(u, "Şifreniz değiştirildi", "Hesap şifreniz başarıyla güncellendi.", "sistem")
    emails.sifre_degisti(u, request)
    return ok({"mesaj": "Şifreniz güncellendi."})


@yontem("POST")
@giris_gerekli
@rate_limit("kod")
def iki_fa_ayar(request):
    """
    İki adımlı doğrulamayı aç / kapat.
      Kapatmak : {"aktif": false, "sifre": "..."}
      Açmak    : 1) {"aktif": true, "sifre": "..."}  → e-postaya 6 haneli onay kodu gider
                 2) {"aktif": true, "kod": "123456"} → kod doğruysa 2FA açılır
    Açarken kod istenmesi, e-postanın gerçekten ulaştığını doğrular (yoksa kullanıcı hesabına giremez).
    """
    veri = json_govde(request)
    aktif = veri.get("aktif")
    if aktif is None:
        raise ApiHatasi("'aktif' alanı zorunlu.", "eksik_alan")
    u = request.user
    aktif = bool(aktif)
    sifre = veri.get("sifre") or ""
    kod = str(veri.get("kod") or "").strip()

    # --- Açma 2. adım: kod doğrulama
    if aktif and kod:
        basarili, mesaj = DogrulamaKodu.dogrula(u, DogrulamaKodu.AMAC_2FA_AC, kod)
        if not basarili:
            return hata(mesaj, "kod_hatali", 400, {"kod": mesaj})
        return _iki_fa_degistir(request, u, True)

    if not sifre:
        raise ApiHatasi("Onay için şifrenizi girin.", "eksik_alan", alanlar={"sifre": "Şifrenizi girin."})
    if not u.check_password(sifre):
        raise ApiHatasi("Şifre hatalı.", "sifre_hatali", alanlar={"sifre": "Hatalı."})

    if not aktif:
        if not u.iki_fa_aktif:
            return ok({"iki_fa_aktif": False, "mesaj": "İki adımlı doğrulama zaten kapalı."})
        return _iki_fa_degistir(request, u, False)

    # --- Açma 1. adım: şifre doğru → onay kodu gönder
    if u.iki_fa_aktif:
        return ok({"iki_fa_aktif": True, "mesaj": "İki adımlı doğrulama zaten açık."})
    kod = DogrulamaKodu.olustur(u, DogrulamaKodu.AMAC_2FA_AC)
    if not emails.iki_fa_onay_kodu(u, kod, request):
        return hata(EMAIL_HATA_MESAJI.replace("'Kodu tekrar gönder'e basın", "tekrar deneyin"), "email_gonderilemedi", 503)
    return ok({"iki_fa_aktif": False, "kod_gonderildi": True, "email": u.email,
               "mesaj": f"{u.email} adresine 6 haneli onay kodu gönderdik."})


def _iki_fa_degistir(request, u, aktif):
    u.iki_fa_aktif = aktif
    u.save(update_fields=["iki_fa_aktif"])
    durum = "açıldı" if aktif else "kapatıldı"
    Bildirim.gonder(u, f"İki adımlı doğrulama {durum}", f"Hesabınız için 2FA {durum}.", "sistem")
    emails.iki_fa_durum(u, aktif, request)
    return ok({"iki_fa_aktif": aktif, "mesaj": f"İki adımlı doğrulama {durum}."})


@yontem("POST")
@rate_limit("sifre_sifirla")
def sifre_sifirla(request):
    email = (zorunlu(json_govde(request), "email")[0] or "").strip().lower()
    u = User.objects.filter(email__iexact=email, is_active=True).first()
    if u:
        uid = urlsafe_base64_encode(force_bytes(u.pk))
        token = default_token_generator.make_token(u)
        link = f"{settings.DUCKCINE['SITE_URL']}/?sifre_sifirla={uid}&token={token}"
        emails.sifre_sifirlama(u, link, request)
    # Hesap var/yok bilgisini sızdırmamak için her durumda aynı yanıt
    return ok({"mesaj": "Bu e-posta kayıtlıysa şifre sıfırlama bağlantısı gönderildi."})


@yontem("POST")
@rate_limit("sifre_sifirla")
def sifre_sifirla_onay(request):
    uid, token, sifre, sifre_tekrar = zorunlu(json_govde(request), "uid", "token", "sifre", "sifre_tekrar")
    try:
        u = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)), is_active=True)
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        u = None
    if u is None or not default_token_generator.check_token(u, token):
        raise ApiHatasi("Bağlantı geçersiz veya süresi dolmuş.", "token_gecersiz")
    _sifre_kontrol(sifre, sifre_tekrar, u)
    u.set_password(sifre)
    u.save()
    Bildirim.gonder(u, "Şifreniz sıfırlandı", "Hesap şifreniz e-posta bağlantısıyla yenilendi.", "sistem")
    emails.sifre_degisti(u, request, sifirlama=True)
    return ok({"mesaj": "Şifreniz güncellendi. Yeni şifrenizle giriş yapabilirsiniz."})


# --- bildirimler -------------------------------------------------------------
@yontem("GET", "DELETE")
@giris_gerekli
def bildirimler(request):
    qs = request.user.bildirimler.all()
    if request.method == "DELETE":
        # ?id=5 → tek bildirim, parametresiz → hepsi
        if request.GET.get("id"):
            qs = qs.filter(pk=tam_sayi(request.GET["id"]))
        silinen = qs.delete()[0]
        return ok({"silinen": silinen})
    liste = list(qs[:100])
    return ok(
        {
            "bildirimler": [b.to_dict() for b in liste],
            "okunmamis": request.user.bildirimler.filter(okundu=False).count(),
        }
    )


@yontem("DELETE")
@giris_gerekli
def bildirim_sil(request, pk):
    silinen = request.user.bildirimler.filter(pk=pk).delete()[0]
    if not silinen:
        return hata("Bildirim bulunamadı.", "bulunamadi", 404)
    return ok()


@yontem("POST")
@giris_gerekli
def bildirim_okundu(request):
    veri = json_govde(request)
    qs = request.user.bildirimler.filter(okundu=False)
    if veri.get("id"):
        qs = qs.filter(pk=tam_sayi(veri["id"]))
    qs.update(okundu=True)
    return ok({"okunmamis": request.user.bildirimler.filter(okundu=False).count()})
