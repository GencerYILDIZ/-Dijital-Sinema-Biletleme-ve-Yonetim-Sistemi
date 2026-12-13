"""
Bilet satışının iş mantığı. View'lar ince tutulur; kurallar burada.

ÇİFT SATIŞA KARŞI İKİ KATMAN
  1) Satır kilitleme: rezervasyon sırasında ilgili Seans satırı
     `select_for_update()` ile kilitlenir. Aynı seansa aynı anda gelen iki istek
     sıraya girer; ikincisi, birincinin yazdığı biletleri görür ve 409 alır.
     (PostgreSQL'de gerçek satır kilidi.)
  2) Tekillik kuralı: Bilet tablosunda (seans, koltuk) için "rezerve/satıldı"
     durumunda en fazla bir kayıt olabilir. Kilit bir şekilde atlansa bile
     veritabanı ikinci kaydı reddeder (IntegrityError → 409).
"""
import logging
from decimal import Decimal

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import Bildirim
from cinema.models import Film, Koltuk, Seans
from core import emails
from core.api import ApiHatasi

from . import bakiye as site_bakiye
from .invoice import fatura_pdf
from .models import BakiyeHareketi, Bilet, Fatura, KayitliKart, Siparis
from .payments import OdemeHatasi, saglayici_getir

logger = logging.getLogger("duckcine")


def suresi_dolanlari_temizle(seans_id=None):
    """Süresi geçmiş rezervasyonları boşa düşürür. Hem istek anında hem cron/komutla çağrılır."""
    simdi = timezone.now()
    biletler = Bilet.objects.filter(durum=Bilet.REZERVE, rezervasyon_bitis__lte=simdi)
    siparisler = Siparis.objects.filter(durum=Siparis.BEKLEMEDE, rezervasyon_bitis__lte=simdi)
    if seans_id:
        biletler = biletler.filter(seans_id=seans_id)
        siparisler = siparisler.filter(seans_id=seans_id)
    b = biletler.update(durum=Bilet.SURESI_DOLDU)
    s = siparisler.update(durum=Siparis.SURESI_DOLDU)
    return b, s


def _siparisi_birak(siparis, durum):
    siparis.biletler.filter(durum=Bilet.REZERVE).update(durum=Bilet.SURESI_DOLDU)
    siparis.durum = durum
    siparis.save(update_fields=["durum"])


def rezervasyon_yap(kullanici, seans_id, koltuk_idleri):
    ayar = settings.DUCKCINE
    if not isinstance(koltuk_idleri, list) or not koltuk_idleri:
        raise ApiHatasi("En az bir koltuk seçmelisiniz.", "koltuk_yok")
    try:
        koltuk_idleri = sorted({int(k) for k in koltuk_idleri})
    except (TypeError, ValueError):
        raise ApiHatasi("Koltuk listesi geçersiz.", "gecersiz_koltuk")
    if len(koltuk_idleri) > ayar["TEK_SEFERDE_MAX_KOLTUK"]:
        raise ApiHatasi(f"Tek seferde en fazla {ayar['TEK_SEFERDE_MAX_KOLTUK']} koltuk seçebilirsiniz.", "cok_koltuk")

    with transaction.atomic():
        try:
            # KİLİT: bu seans için eşzamanlı rezervasyonlar burada sıraya girer
            seans = Seans.objects.select_for_update().get(pk=seans_id)
        except Seans.DoesNotExist:
            raise ApiHatasi("Seans bulunamadı.", "bulunamadi", 404)
        seans = Seans.objects.select_related("film", "salon").get(pk=seans.pk)

        if not seans.aktif or seans.baslangic <= timezone.now():
            raise ApiHatasi("Bu seans satışa kapalı.", "seans_kapali", 409)
        if seans.film.vizyon_durumu != Film.VIZYONDA:
            raise ApiHatasi("Bu film şu an vizyonda değil.", "vizyonda_degil", 409)

        suresi_dolanlari_temizle(seans.id)

        # Kullanıcının aynı seanstaki yarım kalmış siparişi varsa bırak (koltuk değiştirme)
        for eski in Siparis.objects.filter(kullanici=kullanici, seans=seans, durum=Siparis.BEKLEMEDE):
            _siparisi_birak(eski, Siparis.IPTAL)

        koltuklar = list(Koltuk.objects.filter(pk__in=koltuk_idleri, salon_id=seans.salon_id, aktif=True))
        if len(koltuklar) != len(koltuk_idleri):
            raise ApiHatasi("Seçilen koltuklardan bazıları bu salonda yok.", "gecersiz_koltuk")

        dolu = list(
            Bilet.objects.dolu().filter(seans=seans, koltuk_id__in=koltuk_idleri).select_related("koltuk")
        )
        if dolu:
            kodlar = sorted(b.koltuk.kod for b in dolu)
            raise ApiHatasi(
                f"Bu koltuk az önce alındı: {', '.join(kodlar)}. Lütfen başka koltuk seçin.",
                "koltuk_dolu",
                409,
                ek={"dolu_koltuklar": [b.koltuk_id for b in dolu], "dolu_kodlar": kodlar},
            )

        bitis = timezone.now() + ayar["REZERVASYON_SURESI"]
        siparis = Siparis.objects.create(
            kullanici=kullanici, seans=seans, rezervasyon_bitis=bitis, tutar=seans.fiyat * len(koltuklar)
        )
        try:
            with transaction.atomic():  # savepoint: IntegrityError dış işlemi bozmasın
                Bilet.objects.bulk_create(
                    [
                        Bilet(siparis=siparis, kullanici=kullanici, seans=seans, koltuk=k, fiyat=seans.fiyat,
                              rezervasyon_bitis=bitis)
                        for k in koltuklar
                    ]
                )
        except IntegrityError:
            # 2. savunma hattı: tekillik kuralı devreye girdi
            raise ApiHatasi("Bu koltuk az önce alındı. Lütfen başka koltuk seçin.", "koltuk_dolu", 409)

    return siparis


def rezervasyon_iptal(kullanici, siparis_no):
    with transaction.atomic():
        siparis = Siparis.objects.select_for_update().filter(kullanici=kullanici, siparis_no=siparis_no).first()
        if not siparis:
            raise ApiHatasi("Sipariş bulunamadı.", "bulunamadi", 404)
        if siparis.durum != Siparis.BEKLEMEDE:
            raise ApiHatasi("Bu sipariş artık iptal edilemez.", "durum_uygun_degil", 409)
        _siparisi_birak(siparis, Siparis.IPTAL)
    return siparis


def odeme_yap(kullanici, veri):
    siparis_no = veri.get("siparis_no")
    if not siparis_no:
        raise ApiHatasi("Sipariş numarası eksik.", "eksik_alan", alanlar={"siparis_no": "Zorunlu."})
    if not veri.get("on_bilgilendirme_onay") or not veri.get("mesafeli_satis_onay"):
        raise ApiHatasi(
            "Ön Bilgilendirme Formu ve Mesafeli Satış Sözleşmesi'ni onaylamalısınız.",
            "onay_gerekli",
            alanlar={"on_bilgilendirme_onay": "Zorunlu", "mesafeli_satis_onay": "Zorunlu"},
        )

    kart_id, kart_token = veri.get("kart_id"), veri.get("kart_token")
    kart_kaydet = bool(veri.get("kart_kaydet"))  # varsayılan: kaydetme (KVKK açık rıza)
    bakiye_kullan = str(veri.get("bakiye_kullan", "")).lower() in ("1", "true", "evet")

    saglayici = saglayici_getir()
    kayitli = None
    if kart_id:
        kayitli = KayitliKart.objects.filter(pk=kart_id, kullanici=kullanici).first()
        if not kayitli:
            raise ApiHatasi("Kayıtlı kart bulunamadı.", "kart_yok", 404)

    sure_doldu = basarisiz = False
    sonuc = None
    with transaction.atomic():
        siparis = (
            Siparis.objects.select_for_update()
            .filter(kullanici=kullanici, siparis_no=siparis_no)
            .first()
        )
        if not siparis:
            raise ApiHatasi("Sipariş bulunamadı.", "bulunamadi", 404)
        if siparis.durum == Siparis.ODENDI:
            raise ApiHatasi("Bu sipariş zaten ödendi.", "zaten_odendi", 409)
        if siparis.durum != Siparis.BEKLEMEDE or siparis.suresi_doldu_mu:
            if siparis.durum == Siparis.BEKLEMEDE:
                _siparisi_birak(siparis, Siparis.SURESI_DOLDU)
            sure_doldu = True

        if not sure_doldu:
            # Site bakiyesi: önce bakiyeden düşülür, kalan karttan çekilir
            kullanilacak = Decimal("0")
            if bakiye_kullan:
                site_bakiye.kilitle(kullanici)
                kullanilacak = min(site_bakiye.bakiye(kullanici), siparis.tutar)
            kalan = siparis.tutar - kullanilacak
            if kalan > 0 and not kart_id and not kart_token:
                raise ApiHatasi("Kayıtlı bir kart seçin veya yeni kart bilgisi girin.", "kart_yok")
            if kalan > 0:
                basarisiz, sonuc = _tahsil_et(saglayici, siparis, kullanici, kayitli, kart_token, kart_kaydet, veri, kalan)
            else:
                _bakiyeyle_ode(siparis)
            if not basarisiz and kullanilacak > 0:
                siparis.bakiye_tutari = kullanilacak
                siparis.save(update_fields=["bakiye_tutari"])
                site_bakiye.hareket(kullanici, -kullanilacak, BakiyeHareketi.ODEME,
                                    f"{siparis.seans.film.ad} bileti ({siparis.siparis_no})", siparis=siparis)

    if sure_doldu:
        raise ApiHatasi(
            "Rezervasyon süreniz doldu, koltuklar serbest bırakıldı. Lütfen tekrar seçin.", "sure_doldu", 409
        )
    if basarisiz:
        # Hata transaction dışında fırlatılır ki "başarısız" durumu veritabanına yazılsın
        raise ApiHatasi(f"{sonuc.hata} Koltuklarınız serbest bırakıldı.", "odeme_reddedildi", 402)

    siparis = Siparis.objects.select_related("seans__film", "seans__salon", "kullanici").get(pk=siparis.pk)
    _odeme_sonrasi(siparis)
    return siparis


def _bakiyeyle_ode(siparis):
    """Tutarın tamamı site bakiyesinden ödenir; kart ve ödeme kuruluşu kullanılmaz."""
    siparis.saglayici = "bakiye"
    siparis.saglayici_islem_no = f"BKY-{siparis.siparis_no}"
    siparis.on_bilgilendirme_onay = True
    siparis.mesafeli_satis_onay = True
    siparis.durum = Siparis.ODENDI
    siparis.odeme_tarihi = timezone.now()
    siparis.save()
    siparis.biletler.filter(durum=Bilet.REZERVE).update(durum=Bilet.SATILDI)


def _tahsil_et(saglayici, siparis, kullanici, kayitli, kart_token, kart_kaydet, veri, tutar=None):
    """Kilitli sipariş üzerinde ödemeyi alır. (başarısız_mı, sonuç) döndürür."""
    try:
        sonuc = saglayici.odeme_al(
            tutar=siparis.tutar if tutar is None else tutar,
            siparis_no=siparis.siparis_no,
            kart_token=None if kayitli else kart_token,
            kayitli_token=kayitli.token if kayitli else None,
            kart_kaydet=kart_kaydet and not kayitli,
            alici_email=kullanici.email,
        )
    except OdemeHatasi as e:
        raise ApiHatasi(str(e), "odeme_hatasi", 400)

    siparis.saglayici = saglayici.ad
    siparis.on_bilgilendirme_onay = True
    siparis.mesafeli_satis_onay = True
    siparis.kart_son4, siparis.kart_marka = sonuc.son4, sonuc.marka

    if not sonuc.basarili:
        # Plan: ödeme başarısızsa rezervasyon kalkar, koltuk boşa düşer
        siparis.hata_mesaji = sonuc.hata[:255]
        siparis.save()
        _siparisi_birak(siparis, Siparis.BASARISIZ)
        return True, sonuc

    siparis.durum = Siparis.ODENDI
    siparis.saglayici_islem_no = sonuc.islem_no
    siparis.odeme_tarihi = timezone.now()
    siparis.save()
    siparis.biletler.filter(durum=Bilet.REZERVE).update(durum=Bilet.SATILDI)
    if sonuc.kart:
        KayitliKart.objects.get_or_create(
            saglayici=saglayici.ad,
            token=sonuc.kart.token,
            defaults=dict(
                kullanici=kullanici,
                kart_adi=(veri.get("kart_adi") or "").strip()[:50] or f"{sonuc.kart.marka} kartım",
                son4=sonuc.kart.son4,
                marka=sonuc.kart.marka,
                son_kullanma_ay=sonuc.kart.ay,
                son_kullanma_yil=sonuc.kart.yil,
            ),
        )
    return False, sonuc


def _odeme_sonrasi(siparis):
    """Ödeme kesinleşti; fatura/bildirim/e-posta hatası satışı geri almaz."""
    kullanici = siparis.kullanici
    pdf = None
    try:
        fatura, pdf = fatura_olustur(siparis)
    except Exception:  # noqa: BLE001
        logger.exception("Fatura üretilemedi: %s", siparis.siparis_no)
    koltuklar = ", ".join(
        b.koltuk.kod for b in siparis.biletler.select_related("koltuk").order_by("koltuk__sira", "koltuk__numara")
    )
    yerel = timezone.localtime(siparis.seans.baslangic)
    Bildirim.gonder(
        kullanici,
        "Biletiniz hazır 🎟️",
        f"{siparis.seans.film.ad} – {yerel:%d.%m %H:%M}, {siparis.seans.salon.ad}, koltuk: {koltuklar}",
        "bilet",
        "biletlerim",
    )
    emails.bilet_onayi(siparis, pdf)


def fatura_olustur(siparis):
    """Siparişin faturasını (yoksa) oluşturur. (fatura, pdf_bytes) döndürür."""
    mevcut = Fatura.objects.filter(siparis=siparis).first()
    if mevcut and mevcut.pdf:
        try:
            with mevcut.pdf.open("rb") as f:
                return mevcut, f.read()
        except (FileNotFoundError, OSError):
            pass  # PDF dosyası silinmiş/taşınmış: aşağıda aynı numarayla yeniden üretilir

    oran = settings.DUCKCINE["KDV_ORANI"]
    for _ in range(5):  # numara çakışmasına karşı birkaç deneme
        try:
            with transaction.atomic():
                fatura = mevcut or Fatura(siparis=siparis, numara=Fatura.yeni_numara(), kdv_orani=oran)
                fatura.toplam = siparis.tutar
                fatura.matrah, fatura.kdv_tutari = Fatura.hesapla(siparis.tutar, oran)
                fatura.save()
                break
        except IntegrityError:
            mevcut = Fatura.objects.filter(siparis=siparis).first()
    else:
        raise RuntimeError("Fatura numarası üretilemedi")

    pdf = fatura_pdf(fatura)
    if fatura.pdf:
        fatura.pdf = ""
    fatura.pdf.save(f"{fatura.numara}.pdf", ContentFile(pdf), save=True)
    return fatura, pdf


def bilet_iptal(kullanici, bilet_id):
    """Bilet iptal edilir; ücret karta değil site bakiyesine eklenir (sonraki alımlarda kullanılır)."""
    with transaction.atomic():
        bilet = (
            Bilet.objects.select_for_update()
            .filter(pk=bilet_id, kullanici=kullanici)
            .select_related("seans__film", "seans__salon", "koltuk", "siparis")
            .first()
        )
        if not bilet:
            raise ApiHatasi("Bilet bulunamadı.", "bulunamadi", 404)
        if bilet.durum != Bilet.SATILDI:
            raise ApiHatasi("Bu bilet iptal edilemez.", "durum_uygun_degil", 409)
        if bilet.giris_zamani is not None:
            raise ApiHatasi("Salona girişte kullanılmış bilet iptal edilemez.", "bilet_kullanildi", 409)
        if not bilet.iptal_edilebilir_mi():
            saat = settings.DUCKCINE["IPTAL_SON_SAAT"]
            raise ApiHatasi(f"Biletler seanstan en geç {saat} saat öncesine kadar iptal edilebilir.", "iptal_suresi_gecti", 409)

        siparis = Siparis.objects.select_for_update().get(pk=bilet.siparis_id)
        site_bakiye.kilitle(kullanici)
        yerel_seans = timezone.localtime(bilet.seans.baslangic)
        site_bakiye.hareket(
            kullanici, bilet.fiyat, BakiyeHareketi.IADE,
            f"{bilet.seans.film.ad} {yerel_seans:%d.%m %H:%M}, koltuk {bilet.koltuk.kod} iptali",
            siparis=siparis, bilet=bilet,
        )

        bilet.durum = Bilet.IPTAL  # koltuk tekrar satışa açılır (tekillik kuralı sadece aktif biletlere bakar)
        bilet.iptal_tarihi = timezone.now()
        bilet.save(update_fields=["durum", "iptal_tarihi"])

        siparis.iade_tutari = (siparis.iade_tutari or Decimal("0")) + bilet.fiyat
        siparis.iade_islem_no = "BAKIYE"
        if not siparis.biletler.filter(durum=Bilet.SATILDI).exists():
            siparis.durum = Siparis.IPTAL
        siparis.save(update_fields=["iade_tutari", "iade_islem_no", "durum"])

    yerel = timezone.localtime(bilet.seans.baslangic)
    Bildirim.gonder(
        kullanici,
        "Biletiniz iptal edildi",
        f"{bilet.seans.film.ad} – {yerel:%d.%m %H:%M}, koltuk {bilet.koltuk.kod}. {bilet.fiyat} ₺ site bakiyenize eklendi.",
        "iptal",
        "biletlerim",
    )
    emails.bilet_iptal(bilet, bilet.fiyat, bakiye=site_bakiye.bakiye(kullanici))
    return bilet
