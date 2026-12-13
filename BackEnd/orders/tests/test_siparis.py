import threading
from datetime import timedelta

from django.core import mail
from django.db import IntegrityError, connection, transaction
from django.test import Client, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from core.tests.yardimci import ApiTestCase
from orders.models import Bilet, Fatura, KayitliKart, Siparis


class SatisTestleri(ApiTestCase):
    def test_uctan_uca_satin_alma(self):
        self.giris()
        veri = self.satin_al((0, 1), kart_kaydet=True)
        self.assertEqual(len(veri["biletler"]), 2)
        self.assertEqual(veri["siparis"]["tutar"], 400.0)
        self.assertEqual(veri["aktif_bilet_sayisi"], 2)
        self.assertTrue(veri["fatura_no"].startswith("DCA"))
        self.assertEqual(Bilet.objects.filter(durum=Bilet.SATILDI).count(), 2)
        # fatura: KDV dahil 400 → matrah 333.33 + KDV 66.67
        f = Fatura.objects.get()
        self.assertEqual(str(f.matrah), "333.33")
        self.assertEqual(str(f.kdv_tutari), "66.67")
        # e-posta + PDF eki + bildirim
        self.assertTrue(any(m.attachments for m in mail.outbox))
        self.assertGreaterEqual(veri["okunmamis_bildirim"], 1)
        # kart kaydedildi; numara/CVV yok
        kart = KayitliKart.objects.get()
        self.assertEqual(kart.son4, "4242")
        self.assertNotIn("4242424242424242", kart.token)
        # PDF fatura ucu
        r = self.client.get(f"/api/biletler/{veri['biletler'][0]['id']}/fatura/")
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))

    def test_kayitli_kartla_odeme(self):
        self.giris()
        self.satin_al((0,), kart_kaydet=True)
        kart = KayitliKart.objects.get()
        siparis_no = self.rezerve((5,)).json()["siparis"]["siparis_no"]
        r = self.post("/api/odeme/", {"siparis_no": siparis_no, "kart_id": kart.id,
                                      "on_bilgilendirme_onay": True, "mesafeli_satis_onay": True})
        self.assertEqual(r.status_code, 200, r.content)

    def test_dolu_koltuk_ikinci_kullaniciya_satilmaz(self):
        self.giris()
        self.assertEqual(self.rezerve((0, 1)).status_code, 201)
        c2 = Client()
        self.giris(self.user2, c2)
        r = self.rezerve((1, 2), c2)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["kod"], "koltuk_dolu")
        self.assertEqual(r.json()["dolu_kodlar"], ["A2"])

    def test_tekillik_kurali_veritabani_seviyesinde(self):
        self.giris()
        self.satin_al((0,))
        b = Bilet.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Bilet.objects.create(siparis=b.siparis, kullanici=self.user2, seans=self.seans, koltuk=b.koltuk,
                                 fiyat=1, rezervasyon_bitis=timezone.now() + timedelta(minutes=5))

    def test_rezervasyon_suresi_dolunca_koltuk_bosalir(self):
        self.giris()
        siparis_no = self.rezerve((0,)).json()["siparis"]["siparis_no"]
        Siparis.objects.update(rezervasyon_bitis=timezone.now() - timedelta(seconds=1))
        Bilet.objects.update(rezervasyon_bitis=timezone.now() - timedelta(seconds=1))
        c2 = Client()
        self.giris(self.user2, c2)
        self.assertEqual(self.rezerve((0,), c2).status_code, 201)
        r = self.post("/api/odeme/", {"siparis_no": siparis_no, "kart_token": self.kart_token(),
                                      "on_bilgilendirme_onay": True, "mesafeli_satis_onay": True})
        self.assertEqual(r.json()["kod"], "sure_doldu")

    def test_reddedilen_kart_rezervasyonu_kaldirir(self):
        self.giris()
        siparis_no = self.rezerve((0,)).json()["siparis"]["siparis_no"]
        r = self.post("/api/odeme/", {"siparis_no": siparis_no, "kart_token": self.kart_token("4000000000000002"),
                                      "on_bilgilendirme_onay": True, "mesafeli_satis_onay": True})
        self.assertEqual(r.status_code, 402)
        self.assertEqual(Siparis.objects.get().durum, Siparis.BASARISIZ)
        self.assertFalse(Bilet.objects.dolu().exists())

    def test_sozlesme_onayi_zorunlu_ve_gecersiz_kart(self):
        self.giris()
        siparis_no = self.rezerve((0,)).json()["siparis"]["siparis_no"]
        r = self.post("/api/odeme/", {"siparis_no": siparis_no, "kart_token": "x"})
        self.assertEqual(r.json()["kod"], "onay_gerekli")
        r = self.post("/api/odeme/sandbox/kart-token/", {"kart_no": "1234", "ay": 1, "yil": 2020, "cvv": "1"})
        self.assertEqual(set(r.json()["alanlar"]), {"kart_no", "son_kullanma", "cvv"})

    def test_ayni_siparis_iki_kez_odenemez(self):
        self.giris()
        siparis_no = self.rezerve((0,)).json()["siparis"]["siparis_no"]
        govde = {"siparis_no": siparis_no, "on_bilgilendirme_onay": True, "mesafeli_satis_onay": True}
        self.assertEqual(self.post("/api/odeme/", {**govde, "kart_token": self.kart_token()}).status_code, 200)
        r = self.post("/api/odeme/", {**govde, "kart_token": self.kart_token()})
        self.assertEqual(r.json()["kod"], "zaten_odendi")

    def test_iptal_ve_kural(self):
        self.giris()
        veri = self.satin_al((0,))
        bilet_id = veri["biletler"][0]["id"]
        r = self.post(f"/api/biletler/{bilet_id}/iptal/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Siparis.objects.get().durum, Siparis.IPTAL)
        # koltuk tekrar satışa açıldı
        self.assertEqual(self.rezerve((0,)).status_code, 201)
        # seansa 1 saat kala iptal edilemez
        self.seans.baslangic = timezone.now() + timedelta(hours=1)
        self.seans.save()
        veri = self.satin_al((3,))
        r = self.post(f"/api/biletler/{veri['biletler'][0]['id']}/iptal/")
        self.assertEqual(r.json()["kod"], "iptal_suresi_gecti")

    def test_biletlerim_aktif_gecmis_ve_temizle(self):
        self.giris()
        self.satin_al((0,))
        r = self.client.get("/api/biletler/").json()
        self.assertEqual(r["aktif_sayi"], 1)
        self.seans.baslangic = timezone.now() - timedelta(hours=3)
        self.seans.save()
        r = self.client.get("/api/biletler/").json()
        self.assertEqual((len(r["aktif"]), len(r["gecmis"])), (0, 1))
        self.client.delete("/api/biletler/gecmis/")
        self.assertEqual(self.client.get("/api/biletler/").json()["gecmis"], [])

    def test_baskasinin_biletine_erisilemez(self):
        self.giris()
        veri = self.satin_al((0,))
        bid = veri["biletler"][0]["id"]
        c2 = Client()
        self.giris(self.user2, c2)
        self.assertEqual(c2.get(f"/api/biletler/{bid}/fatura/").status_code, 404)
        self.assertEqual(self.post(f"/api/biletler/{bid}/iptal/", client=c2).status_code, 404)

    def test_herhangi_bir_kart_numarasi_kabul_edilir(self):
        self.giris()
        siparis_no = self.rezerve((0,)).json()["siparis"]["siparis_no"]
        r = self.post("/api/odeme/", {"siparis_no": siparis_no, "kart_token": self.kart_token("1234567812345678"),
                                      "on_bilgilendirme_onay": True, "mesafeli_satis_onay": True})
        self.assertEqual(r.status_code, 200, r.content)

    def test_kart_ekle_ve_sil(self):
        self.giris()
        r = self.post("/api/kartlar/", {"kart_token": self.kart_token("5555555555554444"), "kart_adi": "Maaş Kartım"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["kart"]["marka"], "Mastercard")
        kid = r.json()["kart"]["id"]
        self.assertEqual(len(self.client.get("/api/kartlar/").json()["kartlar"]), 1)
        self.client.delete(f"/api/kartlar/{kid}/")
        self.assertEqual(self.client.get("/api/kartlar/").json()["kartlar"], [])

    def test_kullanici_sil_komutu(self):
        from io import StringIO
        from django.contrib.auth import get_user_model
        from django.core.management import call_command, CommandError
        self.giris()
        self.satin_al((0,), kart_kaydet=True)
        call_command("kullanici_sil", "ali@test.com", "--evet", stdout=StringIO())
        self.assertFalse(get_user_model().objects.filter(email="ali@test.com").exists())
        self.assertEqual((Siparis.objects.count(), Bilet.objects.count(), Fatura.objects.count(), KayitliKart.objects.count()), (0, 0, 0, 0))
        self.assertFalse(Bilet.objects.dolu().exists())  # koltuk tekrar boşa düştü
        get_user_model().objects.create_superuser("kok", "kok@test.com", "x")
        with self.assertRaises(CommandError):
            call_command("kullanici_sil", "kok", "--evet", stdout=StringIO())

    def test_yasal_metinler(self):
        self.assertIn("KVKK", self.client.get("/api/yasal/kvkk/").json()["metin"])
        self.giris()
        siparis_no = self.rezerve((0,)).json()["siparis"]["siparis_no"]
        r = self.client.get(f"/api/yasal/mesafeli-satis/?siparis_no={siparis_no}").json()
        self.assertIn("Test Filmi", r["metin"])

    def test_gecmis_seans_ve_fazla_koltuk(self):
        self.giris()
        r = self.rezerve(tuple(range(11)))
        self.assertEqual(r.json()["kod"], "cok_koltuk")
        self.seans.baslangic = timezone.now() - timedelta(minutes=1)
        self.seans.save()
        self.assertEqual(self.rezerve((0,)).json()["kod"], "seans_kapali")


@skipUnlessDBFeature("has_select_for_update")
class EsZamanliSatisTesti(TransactionTestCase):
    """
    Gerçek eşzamanlılık testi: iki iş parçacığı aynı koltuğu aynı anda ister, sadece biri kazanmalı.
    PostgreSQL'in satır kilidiyle (select_for_update) çalışır.
    """

    def test_ayni_anda_iki_istek(self):
        from django.contrib.auth import get_user_model
        from cinema.models import Film, Salon, Seans
        from orders.services import rezervasyon_yap
        from core.api import ApiHatasi

        salon = Salon.objects.create(ad="Yarış", sira_sayisi=1, sira_basi_koltuk=2)
        film = Film.objects.create(ad="Yarış Filmi", sure_dk=90)
        seans = Seans.objects.create(film=film, salon=salon, baslangic=timezone.now() + timedelta(days=1), fiyat=100)
        koltuk = salon.koltuklar.first()
        U = get_user_model()
        kullanicilar = [U.objects.create_user(username=f"u{i}", email=f"u{i}@t.com", password="x") for i in range(2)]
        sonuclar, bariyer = [], threading.Barrier(2)

        def dene(u):
            try:
                bariyer.wait()
                rezervasyon_yap(u, seans.id, [koltuk.id])
                sonuclar.append("ok")
            except ApiHatasi as e:
                sonuclar.append(e.kod)
            finally:
                connection.close()

        t = [threading.Thread(target=dene, args=(u,)) for u in kullanicilar]
        [x.start() for x in t]
        [x.join() for x in t]
        self.assertEqual(sorted(sonuclar), ["koltuk_dolu", "ok"])
