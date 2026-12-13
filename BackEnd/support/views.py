from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from accounts.models import Bildirim
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core import emails
from core.api import (
    ApiHatasi, giris_gerekli, hata, json_govde, ok, rate_limit, tam_sayi, yetkili_gerekli, yontem, zorunlu,
)

from .bot import ollama_sor
from .models import SSS, DestekMesaji, DestekYaniti


@yontem("GET")
@giris_gerekli
def sorular(request):
    """Botun başlangıç soru butonları (yapay zekâ asistanı sadece üyelere açık)."""
    qs = SSS.objects.filter(aktif=True)
    kategori = request.GET.get("kategori")
    if kategori:
        qs = qs.filter(kategori=kategori)
    return ok({"sorular": [s.to_dict() for s in qs]})


@yontem("POST")
@giris_gerekli
@rate_limit("bot")
def bot(request):
    """Gövde: {"soru_id": 3}. Kullanıcının yazdığı metin kabul edilmez."""
    soru_id = tam_sayi(zorunlu(json_govde(request), "soru_id")[0], "soru_id")
    sss = SSS.objects.filter(pk=soru_id, aktif=True).prefetch_related("ilgili").first()
    if not sss:
        return hata("Soru bulunamadı.", "bulunamadi", 404)
    cevap, kaynak = ollama_sor(sss, request.user)
    ilgili = [s.to_dict() for s in sss.ilgili.filter(aktif=True)[:3]]
    if not ilgili:
        ilgili = [s.to_dict() for s in SSS.objects.filter(aktif=True, kategori=sss.kategori).exclude(pk=sss.pk)[:3]]
    return ok({"soru": sss.soru, "cevap": cevap, "kaynak": kaynak, "ilgili_sorular": ilgili})


OTOMATIK_ILK_MESAJ = (
    "Merhaba {ad}, talebiniz bize ulaştı (talep no: {no}). 🦆\n\n"
    "Destek ekibimiz talepleri geliş sırasına göre yanıtlıyor. Genellikle birkaç saat içinde, "
    "yoğun dönemlerde ise en geç 1–2 iş günü içinde size buradan dönüş yapacağız. Yanıt geldiğinde "
    "bildirim alacaksınız.\n\nBu arada eklemek istediğiniz bir şey olursa bu sohbete yazabilirsiniz. "
    "Sabrınız için şimdiden teşekkür ederiz. 💜"
)


def _hedef(talep):
    return f"destek:{talep.id}"


def _sohbet(talep, kime="kullanici"):
    """Talebin tüm mesajları: ilk mesaj + yanıtlar (eski → yeni). Kullanıcıya yönetici adı gönderilmez."""
    ilk = {
        "id": 0,
        "yazan": "kullanici",
        "ad": talep.ad or (talep.kullanici.ad_soyad if talep.kullanici else "Kullanıcı"),
        "metin": talep.mesaj,
        "tarih": talep.tarih.isoformat(),
    }
    mesajlar = [y.to_dict() for y in talep.yanitlar.select_related("yazar", "talep")]
    if kime == "kullanici":
        for m in mesajlar:
            m.pop("yazar_adi", None)
    return [ilk] + mesajlar


def _talep_ozet(talep, kime):
    """Liste satırı. kime='kullanici' → destek yanıtlarından okunmamışlar; 'admin' → kullanıcı mesajlarından."""
    d = talep.to_dict()
    son = talep.yanitlar.order_by("-tarih", "-id").first()
    d["son_mesaj"] = (son.metin if son else talep.mesaj)[:140]
    d["son_yazan"] = son.yazan if son else "kullanici"
    if kime == "kullanici":
        d["okunmamis"] = talep.yanitlar.filter(yazan=DestekYaniti.DESTEK, okundu=False).count()
    else:
        d["okunmamis"] = talep.yanitlar.filter(yazan=DestekYaniti.KULLANICI, okundu=False).count()
    d["mesaj_sayisi"] = talep.yanitlar.count() + 1
    return d


@yontem("POST")
@rate_limit("destek")
def destek_mesaji(request):
    """Yeni destek talebi. Giriş yapmamış kullanıcı ad ve e-posta vermeli."""
    veri = json_govde(request)
    konu, mesaj = zorunlu(veri, "konu", "mesaj")
    konu, mesaj = konu.strip()[:150], mesaj.strip()[:3000]
    if len(mesaj) < 10:
        raise ApiHatasi("Mesajınız en az 10 karakter olmalı.", "kisa_mesaj", alanlar={"mesaj": "Çok kısa."})
    kayit = DestekMesaji(konu=konu, mesaj=mesaj)
    if request.user.is_authenticated:
        kayit.kullanici = request.user
        kayit.ad, kayit.email = request.user.ad_soyad, request.user.email
    else:
        ad, email = zorunlu(veri, "ad", "email")
        try:
            validate_email(email)
        except ValidationError:
            raise ApiHatasi("Geçerli bir e-posta girin.", "gecersiz_email", alanlar={"email": "Geçersiz."})
        kayit.ad, kayit.email = ad.strip()[:120], email.strip().lower()
    with transaction.atomic():
        kayit.son_hareket = timezone.now()
        kayit.save()
        DestekYaniti.objects.create(
            talep=kayit,
            yazan=DestekYaniti.SISTEM,
            metin=OTOMATIK_ILK_MESAJ.format(ad=(kayit.ad or "").split(" ")[0] or "", no=kayit.talep_no).replace("Merhaba ,", "Merhaba,"),
            okundu=True,
        )
    if kayit.kullanici:
        Bildirim.gonder(
            kayit.kullanici, "Destek talebiniz alındı",
            f"{kayit.talep_no} · “{konu}” konulu talebiniz ekibimize iletildi.", "destek", _hedef(kayit),
        )
        yanit = "Talebiniz oluşturuldu. Yanıtları bu sayfadaki “Destek Taleplerim” bölümünden takip edebilirsiniz."
    else:
        yanit = "Mesajınız alındı. Yanıtımızı e-posta adresinize göndereceğiz."
    return ok({"mesaj": yanit, "id": kayit.id, "talep": _talep_ozet(kayit, "kullanici")}, 201)


# --- Kullanıcının kendi talepleri ("Destek Taleplerim") -------------------------
@yontem("GET")
@giris_gerekli
def taleplerim(request):
    qs = DestekMesaji.objects.filter(kullanici=request.user).order_by("-son_hareket", "-tarih")
    liste = [_talep_ozet(t, "kullanici") for t in qs[:50]]
    return ok({"talepler": liste, "okunmamis": sum(t["okunmamis"] for t in liste)})


@yontem("GET", "POST")
@giris_gerekli
def talebim(request, pk):
    """GET: sohbeti getirir ve destek yanıtlarını okundu yapar. POST {metin}: kullanıcı yanıtı."""
    t = DestekMesaji.objects.filter(pk=pk, kullanici=request.user).first()
    if not t:
        return hata("Talep bulunamadı.", "bulunamadi", 404)
    if request.method == "POST":
        metin = (zorunlu(json_govde(request), "metin")[0] or "").strip()[:3000]
        if len(metin) < 2:
            raise ApiHatasi("Mesaj boş olamaz.", "kisa_mesaj", alanlar={"metin": "Boş."})
        with transaction.atomic():
            DestekYaniti.objects.create(talep=t, yazan=DestekYaniti.KULLANICI, yazar=request.user, metin=metin)
            t.son_hareket = timezone.now()
            if t.durum == DestekMesaji.COZULDU:
                t.durum = DestekMesaji.INCELENIYOR   # çözülmüş talebe yazınca yeniden açılır
            t.save(update_fields=["son_hareket", "durum"])
    else:
        t.yanitlar.filter(yazan__in=[DestekYaniti.DESTEK, DestekYaniti.SISTEM], okundu=False).update(okundu=True)
        # Bu talebe ait okunmamış bildirimler de okundu olsun
        request.user.bildirimler.filter(hedef=_hedef(t), okundu=False).update(okundu=True)
    return ok({"talep": _talep_ozet(t, "kullanici"), "mesajlar": _sohbet(t)})


# --- Admin paneli (ön yüzdeki "Admin Paneli" bölümü) -----------------------
@yontem("GET")
@yetkili_gerekli
def admin_mesajlar(request):
    qs = DestekMesaji.objects.select_related("kullanici").order_by("-son_hareket", "-tarih")
    durum = request.GET.get("durum")
    if durum:
        qs = qs.filter(durum=durum)
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(konu__icontains=q) | Q(ad__icontains=q) | Q(email__icontains=q) | Q(mesaj__icontains=q))
    return ok(
        {
            "mesajlar": [_talep_ozet(m, "admin") for m in qs[:200]],
            "sayilar": {d: DestekMesaji.objects.filter(durum=d).count() for d, _ in DestekMesaji.DURUMLAR},
            "okunmamis": DestekYaniti.objects.filter(yazan=DestekYaniti.KULLANICI, okundu=False).count(),
        }
    )


@yontem("GET", "PATCH", "POST", "DELETE")
@yetkili_gerekli
def admin_mesaj(request, pk):
    m = DestekMesaji.objects.filter(pk=pk).select_related("kullanici").first()
    if not m:
        return hata("Talep bulunamadı.", "bulunamadi", 404)
    if request.method == "DELETE":
        m.delete()
        return ok()
    if request.method == "GET":
        m.yanitlar.filter(yazan=DestekYaniti.KULLANICI, okundu=False).update(okundu=True)
        return ok({"talep": _talep_ozet(m, "admin"), "mesajlar": _sohbet(m, "admin")})
    veri = json_govde(request)
    if "durum" in veri:
        if veri["durum"] not in dict(DestekMesaji.DURUMLAR):
            raise ApiHatasi("Geçersiz durum.", "gecersiz", alanlar={"durum": "Geçersiz."})
        eski = m.durum
        m.durum = veri["durum"]
        if m.kullanici and eski != m.durum and m.durum == DestekMesaji.COZULDU:
            Bildirim.gonder(
                m.kullanici, "Destek talebiniz çözüldü",
                f"{m.talep_no} · “{m.konu}” konulu talebiniz çözüldü olarak işaretlendi.", "destek", _hedef(m),
            )
    if "admin_notu" in veri:
        m.admin_notu = (veri["admin_notu"] or "")[:3000]
    m.save()
    return ok({"mesaj": m.to_dict(), "talep": _talep_ozet(m, "admin")})


@yontem("POST")
@yetkili_gerekli
def admin_yanit(request, pk):
    """Destek ekibinin yanıtı → kullanıcıya bildirim + e-posta. Gövde: {metin, cozuldu?: bool}"""
    m = DestekMesaji.objects.filter(pk=pk).select_related("kullanici").first()
    if not m:
        return hata("Talep bulunamadı.", "bulunamadi", 404)
    veri = json_govde(request)
    metin = (zorunlu(veri, "metin")[0] or "").strip()[:3000]
    if len(metin) < 2:
        raise ApiHatasi("Yanıt boş olamaz.", "kisa_mesaj", alanlar={"metin": "Boş."})
    with transaction.atomic():
        y = DestekYaniti.objects.create(talep=m, yazan=DestekYaniti.DESTEK, yazar=request.user, metin=metin)
        m.son_hareket = timezone.now()
        m.durum = DestekMesaji.COZULDU if veri.get("cozuldu") else DestekMesaji.INCELENIYOR
        m.save(update_fields=["son_hareket", "durum"])
    if m.kullanici:
        Bildirim.gonder(
            m.kullanici, "Destek ekibi talebinizi yanıtladı",
            f"{m.talep_no} · {m.konu}: {metin[:90]}{'…' if len(metin) > 90 else ''}", "destek", _hedef(m),
        )
    eposta = emails.destek_yaniti(m, y) if m.email else False
    return ok({"talep": _talep_ozet(m, "admin"), "mesajlar": _sohbet(m, "admin"), "eposta_gonderildi": eposta}, 201)
