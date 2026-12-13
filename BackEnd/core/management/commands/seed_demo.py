"""
Demo verisi: salonlar, filmler (hepsi uydurma), 6 günlük seanslar, SSS, admin ve demo kullanıcı.

    python manage.py seed_demo            # ekler / günceller
    python manage.py seed_demo --sifirla  # film, seans ve bilet verisini silip baştan kurar
"""
import os
import secrets
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from cinema.models import Etiket, Film, Salon, Seans, Tur
from cinema.oneri import etiketleri_olustur
from orders.models import Bilet, Fatura, Siparis
from support.models import SSS

# Demo şifreler koda yazılmaz: .env'den okunur, yoksa her kurulumda rastgele üretilip ekrana yazılır.
ADMIN_SIFRE = os.environ.get("DEMO_ADMIN_SIFRE") or "Admin-" + secrets.token_urlsafe(9)
DEMO_SIFRE = os.environ.get("DEMO_UYE_SIFRE") or "Demo-" + secrets.token_urlsafe(9)


# Örnek siteden (CinemaDuck) gelen filmler. Afişler core/seed_data/afisler'den kopyalanır.
# Yeni filmler sitedeki Admin Paneli > Filmler & Seanslar bölümünden eklenir.
FILMLER = [
    # ad, türler, süre, yaş, puan, yönetmen, afiş, mod etiketleri, kitle etiketleri, konu
    ("Dune: Çöl Gezegeni Bölüm 2", ["Bilim Kurgu", "Macera"], 166, 13, 8.6, "Denis Villeneuve", "dune2.jpg",
     ["heyecan", "dusunmek"], ["arkadas", "yalniz"],
     "Paul Atreides, ailesini yok edenlere karşı Chani ve Fremenlerle birleşirken evrenin geleceğini belirleyecek bir seçimle yüzleşir."),
    ("Oppenheimer", ["Biyografi", "Dram", "Tarih"], 180, 16, 8.9, "Christopher Nolan", "oppenheimer.jpg",
     ["dusunmek", "duygulanmak"], ["yalniz"],
     "Atom bombasının geliştirilmesinde kilit rol oynayan fizikçi J. Robert Oppenheimer'ın hayatı ve vicdani hesaplaşması."),
    ("Spider-Man: Across the Spider-Verse", ["Animasyon", "Aksiyon"], 140, 7, 8.7, "Joaquim Dos Santos", "spiderman.jpg",
     ["heyecan", "gulmek"], ["aile", "arkadas"],
     "Miles Morales, çoklu evrende Örümcek İnsanlardan oluşan bir ekiple karşılaşır ve kahramanlığın anlamını yeniden sorgular."),
    ("Interstellar", ["Bilim Kurgu", "Dram"], 169, 7, 8.7, "Christopher Nolan", "interstellar.jpg",
     ["dusunmek", "duygulanmak"], ["sevgili", "yalniz", "aile"],
     "Dünya yaşanmaz hale gelirken bir grup kâşif, insanlığa yeni bir yuva bulmak için bir solucan deliğinden geçer."),
    ("The Batman", ["Aksiyon", "Suç"], 176, 13, 7.8, "Matt Reeves", "thebatman.jpg",
     ["heyecan"], ["arkadas", "yalniz"],
     "Gotham'da seri cinayetler işleyen Riddler'ın izini süren Batman, şehrin yozlaşmış geçmişine dair sırlarla karşılaşır."),
    ("Inception", ["Bilim Kurgu", "Aksiyon"], 148, 13, 8.8, "Christopher Nolan", "inception.jpg",
     ["dusunmek", "heyecan"], ["arkadas", "sevgili"],
     "Rüyalara girip fikir çalan Dom Cobb'a imkânsız bir görev verilir: birinin zihnine bir fikri yerleştirmek."),
    ("Gladiator II", ["Aksiyon", "Dram"], 148, 16, 7.5, "Ridley Scott", "gladiator2.jpg",
     ["heyecan"], ["arkadas"],
     "Yıllar sonra Roma'ya esir olarak getirilen Lucius, arenada imparatorluğun kaderini değiştirecek bir mücadeleye girer."),
    ("Joker: Folie à Deux", ["Suç", "Dram"], 138, 18, 7.1, "Todd Phillips", "joker2.jpg",
     ["duygulanmak", "dusunmek"], ["yalniz"],
     "Arkham'da yargılanmayı bekleyen Arthur Fleck, hayatına giren Lee ile birlikte kendi gerçekliğini yeniden kurar."),
    # Yakında
    ("Avatar 3: Ateş ve Kül", ["Bilim Kurgu", "Fantastik"], 190, 13, 0, "James Cameron", "avatar3.jpg",
     ["heyecan"], ["aile", "arkadas"],
     "Pandora'da Sully ailesinin hikâyesi, Na'vi'nin yeni ve tehlikeli bir kabilesiyle karşılaşmasıyla devam ediyor."),
]
YAKINDA = {"Avatar 3: Ateş ve Kül"}
# Türkçe dublajı olmayan filmler: tüm seansları altyazılı (orijinal dil + Türkçe altyazı)
SADECE_ALTYAZI = {"Oppenheimer", "Joker: Folie à Deux"}
# Diğer filmlerde gece seansı (21:00) altyazılı, gündüz seansları Türkçe dublaj

SALONLAR = [("Salon 1 (IMAX)", 6, 10), ("Salon 2", 4, 8), ("Salon 3", 5, 8), ("Salon 4", 5, 10)]
# 3,5 saat arayla: en uzun film (180 dk) + 15 dk temizlik sığar
SAATLER = [time(10, 30), time(14, 0), time(17, 30), time(21, 0)]
FIYATLAR = {time(10, 30): Decimal("150.00"), time(14, 0): Decimal("180.00"),
            time(17, 30): Decimal("200.00"), time(21, 0): Decimal("220.00")}
IMAX_FARKI = Decimal("50.00")
AFIS_KLASORU = Path(__file__).resolve().parents[2] / "seed_data" / "afisler"

SSS_LISTESI = [
    ("odeme", "Ödeme nasıl yapılır? Hangi kartlar geçerli?",
     "Koltuklarınızı seçip 'Ödemeye Geç' dedikten sonra kayıtlı kartınızı seçebilir veya yeni kart girebilirsiniz. "
     "Visa, Mastercard ve Troy logolu kredi ve banka kartları geçerlidir. Kart bilgileriniz ödeme kuruluşu tarafından "
     "işlenir, sunucularımızda saklanmaz. 'Kartı kaydet' kutusunu işaretlerseniz sonraki ödemelerde kartı tek tıkla seçebilirsiniz.", False),
    ("iptal", "Biletimi nasıl iptal ederim, ücret iadesi ne zaman yatar?",
     "Biletlerim sayfasında aktif biletinizin yanındaki 'İptal Et' butonuna basmanız yeterli. İptal, seanstan en geç "
     "2 saat öncesine kadar yapılabilir. Ücret ödeme yaptığınız karta hemen iade edilir; bankanıza bağlı olarak "
     "hesabınıza yansıması 2-7 iş günü sürebilir.", True),
    ("fatura", "Faturamı nereden indiririm?",
     "Faturanız ödeme sonrası e-posta adresinize PDF olarak gönderilir. Ayrıca Biletlerim sayfasında her biletin "
     "yanındaki 'Fatura' butonundan istediğiniz zaman indirebilirsiniz.", False),
    ("bilet", "Koltuk seçerken süre neden doluyor?",
     "'Ödemeye Geç' dediğinizde seçtiğiniz koltuklar 10 dakika boyunca sizin adınıza ayrılır; bu sürede başkası o "
     "koltukları alamaz. Süre dolarsa koltuklar tekrar satışa açılır ve yeniden seçim yapmanız gerekir.", False),
    ("hesap", "2FA kodum gelmedi, ne yapmalıyım?",
     "Önce e-postanızın Spam/Gereksiz klasörünü kontrol edin. Kod 5 dakika geçerlidir; gelmediyse kod ekranındaki "
     "'Kodu tekrar gönder' bağlantısını kullanın. Sorun devam ederse destek formundan bize yazın.", False),
    ("bilet", "Yaş sınırı olan filmlere giriş nasıl oluyor?",
     "Film kartlarında yaş sınırı (Genel İzleyici, 7+, 13+, 16+, 18+) belirtilir. Yaş sınırlı filmlerde salon girişinde "
     "kimlik kontrolü yapılabilir; yaş şartını sağlamayan izleyici salona alınmaz ve bu durumda iade yapılmaz.", False),
    ("bilet", "Biletimi sinemada nasıl göstereceğim?",
     "Girişte Biletlerim sayfasındaki bilet kartını veya e-postanızdaki bilet numarasını (DC- ile başlar) göstermeniz "
     "yeterli. Çıktı almanıza gerek yok.", True),
    ("genel", "Salon nerede, nasıl ulaşırım?",
     "Bu bir örnek projedir; salon adresi hayalidir (Örnek Mah. Sinema Cad. No:1). Sistem gerçek bir sinemaya "
     "kurulduğunda işletme kendi adresini ve yol tarifini buraya yazar.", False),
]
SSS_ILGILI = {
    "Ödeme nasıl yapılır? Hangi kartlar geçerli?": ["Faturamı nereden indiririm?", "Koltuk seçerken süre neden doluyor?"],
    "Biletimi nasıl iptal ederim, ücret iadesi ne zaman yatar?": ["Faturamı nereden indiririm?", "Biletimi sinemada nasıl göstereceğim?"],
    "Koltuk seçerken süre neden doluyor?": ["Ödeme nasıl yapılır? Hangi kartlar geçerli?"],
}


class Command(BaseCommand):
    help = "DuckCine demo verisini yükler."

    def add_arguments(self, parser):
        parser.add_argument("--sifirla", action="store_true", help="Film/seans/bilet verisini silip baştan kurar")
        parser.add_argument("--admin-sifre", default=ADMIN_SIFRE)
        parser.add_argument("--gun", type=int, default=6, help="Kaç günlük seans oluşturulacak")

    @transaction.atomic
    def handle(self, *args, **o):
        if o["sifirla"]:
            Fatura.objects.all().delete()
            Bilet.objects.all().delete()
            Siparis.objects.all().delete()
            Seans.objects.all().delete()
            Film.objects.all().delete()
            self.stdout.write(self.style.WARNING("Film, seans ve satış verisi silindi."))

        etiketleri_olustur()
        etiketler = {e.slug: e for e in Etiket.objects.all()}

        salonlar = []
        for ad, sira, koltuk in SALONLAR:
            s, _ = Salon.objects.update_or_create(ad=ad, defaults={"sira_sayisi": sira, "sira_basi_koltuk": koltuk})
            salonlar.append(s)

        bugun = timezone.localdate()
        filmler = []
        for i, (ad, turler, sure, yas, puan, yonetmen, afis, modlar, kitleler, konu) in enumerate(FILMLER):
            f, _ = Film.objects.update_or_create(
                ad=ad,
                defaults=dict(
                    sure_dk=sure, yas_siniri=yas, puan=Decimal(str(puan)), konu=konu, yonetmen=yonetmen,
                    oyuncular="",
                    vizyon_durumu=Film.YAKINDA if ad in YAKINDA else Film.VIZYONDA,
                    vizyon_tarihi=bugun + timedelta(days=60) if ad in YAKINDA else bugun - timedelta(days=i * 3),
                    # Akşamın son seansı her filmde altyazılı; bazı filmlerin dublajı yok
                    dublaj=ad not in SADECE_ALTYAZI,
                    altyazi=True,
                ),
            )
            if afis and not f.afis and (AFIS_KLASORU / afis).exists():
                with open(AFIS_KLASORU / afis, "rb") as dosya:
                    f.afis.save(afis, File(dosya), save=True)
            f.turler.set([Tur.objects.get_or_create(ad=t)[0] for t in turler])
            f.etiketler.set([etiketler[e] for e in modlar + kitleler])
            if f.vizyon_durumu == Film.VIZYONDA:
                filmler.append(f)

        # Seanslar: her gün, her salonda 4 seans; filmler döner
        tz = timezone.get_current_timezone()
        olusan = 0
        for g in range(o["gun"]):
            gun = bugun + timedelta(days=g)
            for si, salon in enumerate(salonlar):
                for ti, saat in enumerate(SAATLER):
                    film = filmler[(g + si * len(SAATLER) + ti) % len(filmler)]
                    baslangic = timezone.make_aware(datetime.combine(gun, saat), tz)
                    _, yeni = Seans.objects.get_or_create(
                        salon=salon, baslangic=baslangic,
                        defaults={
                            "film": film,
                            "fiyat": FIYATLAR[saat] + (IMAX_FARKI if "IMAX" in salon.ad else 0),
                            "dil": Seans.ALTYAZI if (film.ad in SADECE_ALTYAZI or saat == SAATLER[-1]) else Seans.DUBLAJ,
                        },
                    )
                    olusan += yeni

        sss_map = {}
        for i, (kat, soru, cevap, kisisel) in enumerate(SSS_LISTESI):
            s, _ = SSS.objects.update_or_create(
                soru=soru, defaults={"cevap": cevap, "kategori": kat, "sira": i, "kisisel_bilgi": kisisel}
            )
            sss_map[soru] = s
        for soru, ilgililer in SSS_ILGILI.items():
            sss_map[soru].ilgili.set([sss_map[x] for x in ilgililer])

        User = get_user_model()
        admin, yeni_admin = User.objects.get_or_create(
            username="admin",
            defaults={"email": "admin@duckcine.local", "ad_soyad": "DuckCine Admin", "is_staff": True,
                      "is_superuser": True, "email_dogrulandi": True, "kvkk_onay_tarihi": timezone.now(),
                      "sozlesme_onay_tarihi": timezone.now()},
        )
        if yeni_admin:
            admin.set_password(o["admin_sifre"])
            admin.save()
        demo, yeni_demo = User.objects.get_or_create(
            username="demo",
            defaults={"email": "demo@duckcine.local", "ad_soyad": "Demo Kullanıcı", "email_dogrulandi": True,
                      "avatar": "kedi3", "kvkk_onay_tarihi": timezone.now(), "sozlesme_onay_tarihi": timezone.now()},
        )
        if yeni_demo:
            demo.set_password(DEMO_SIFRE)
            demo.save()

        self.stdout.write(self.style.SUCCESS(
            f"Hazır: {len(salonlar)} salon, {len(FILMLER)} film, {olusan} yeni seans, {len(SSS_LISTESI)} SSS."
        ))
        if yeni_admin:
            self.stdout.write(f"  Admin  → kullanıcı adı: admin  şifre: {o['admin_sifre']}")
        if yeni_demo:
            self.stdout.write(f"  Demo   → e-posta: demo@duckcine.local  şifre: {DEMO_SIFRE}")
