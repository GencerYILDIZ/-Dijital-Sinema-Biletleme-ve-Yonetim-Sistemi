"""Salon girişi: kiosk, görevli doğrulaması, QR kod ve giriş kayıtları."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client
from django.utils import timezone

from cinema.models import Seans
from core.tests.yardimci import ApiTestCase
from orders import giris
from orders.models import Bilet, GirisKaydi, KioskCihazi


class SalonGirisiTestleri(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_user(
            username="yonetici", email="admin@test.com", password=self.sifre, ad_soyad="Yönetici",
            email_dogrulandi=True, is_staff=True,
        )
        self.admin_c = Client()
        self.admin_c.force_login(self.admin)

    # --- yardımcılar ---
    def bilet_al(self, koltuk_idx=(0,)):
        self.giris()
        veri = self.satin_al(koltuk_idx)
        return [Bilet.objects.get(pk=b["id"]) for b in veri["biletler"]]

    def seansi_tasi(self, fark):
        Seans.objects.filter(pk=self.seans.pk).update(baslangic=timezone.now() + fark)

    def kiosk_ac(self, ad="Salon önü 1"):
        r = self.post("/api/admin/kiosklar/", {"ad": ad, "cikis_sifresi": "4826"}, self.admin_c)
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["anahtar"]

    def kiosk_okut(self, anahtar, kod):
        return Client().post("/api/kiosk/dogrula/", data={"kod": kod}, content_type="application/json",
                             HTTP_X_KIOSK_ANAHTAR=anahtar)

    # --- testler ---
    def test_qr_ile_kioskta_onay_ve_ikinci_okutma_reddi(self):
        (bilet,) = self.bilet_al()
        self.seansi_tasi(timedelta(minutes=10))
        anahtar = self.kiosk_ac()

        r = self.client.get(f"/api/biletler/{bilet.id}/qr/")
        self.assertEqual(r["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", r.content)

        r = self.kiosk_okut(anahtar, giris.qr_metni(bilet))
        self.assertEqual(r.status_code, 200, r.content)
        veri = r.json()
        self.assertTrue(veri["basarili"])
        self.assertEqual(veri["bilet"]["koltuk"], self.koltuklar[0].kod)
        self.assertNotIn("kisi", veri["bilet"])          # kioskta kişi bilgisi gösterilmez
        self.assertNotIn("email", veri["bilet"])
        bilet.refresh_from_db()
        self.assertIsNotNone(bilet.giris_zamani)

        r = self.kiosk_okut(anahtar, giris.qr_metni(bilet))
        self.assertFalse(r.json()["basarili"])
        self.assertEqual(r.json()["sonuc"], GirisKaydi.KULLANILMIS)
        self.assertEqual(
            list(GirisKaydi.objects.order_by("id").values_list("sonuc", flat=True)),
            [GirisKaydi.ONAYLANDI, GirisKaydi.KULLANILMIS],
        )
        # kullanılmış bilet iptal edilemez
        r = self.post(f"/api/biletler/{bilet.id}/iptal/")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["kod"], "bilet_kullanildi")

    def test_elle_giris_ve_gorevli_sorgulamasi(self):
        (bilet,) = self.bilet_al()
        self.seansi_tasi(timedelta(minutes=5))
        yazilan = " " + bilet.bilet_no.lower().replace("-", " ") + " "      # "dc xxxxxxxx" gibi
        r = self.post("/api/admin/bilet-dogrula/", {"kod": yazilan, "onayla": False}, self.admin_c)
        self.assertTrue(r.json()["basarili"])
        self.assertEqual(r.json()["bilet"]["kisi"], "Ali Veli")              # görevli adı görür
        bilet.refresh_from_db()
        self.assertIsNone(bilet.giris_zamani)                                # sadece sorgu: değişiklik yok
        self.assertFalse(GirisKaydi.objects.exists())

        r = self.post("/api/admin/bilet-dogrula/", {"kod": bilet.bilet_no[3:], "onayla": True}, self.admin_c)
        self.assertTrue(r.json()["basarili"])
        kayit = GirisKaydi.objects.get()
        self.assertEqual(kayit.yontem, GirisKaydi.GOREVLI)
        self.assertEqual(kayit.gorevli, self.admin)

    def test_sahte_qr_ve_olmayan_bilet_reddedilir(self):
        (bilet,) = self.bilet_al()
        self.seansi_tasi(timedelta(minutes=5))
        anahtar = self.kiosk_ac()
        qr = giris.qr_metni(bilet)
        sahte = qr[:-3] + ("222" if not qr.endswith("222") else "333")
        self.assertEqual(self.kiosk_okut(anahtar, sahte).json()["sonuc"], GirisKaydi.GECERSIZ_QR)
        self.assertEqual(self.kiosk_okut(anahtar, "DC-ZZZZZZZZ").json()["sonuc"], GirisKaydi.BULUNAMADI)
        self.assertEqual(self.kiosk_okut(anahtar, "<script>").json()["sonuc"], GirisKaydi.BULUNAMADI)
        self.assertEqual(self.kiosk_okut(anahtar, "https://kotu.site").json()["sonuc"], GirisKaydi.BULUNAMADI)
        bilet.refresh_from_db()
        self.assertIsNone(bilet.giris_zamani)
        self.assertEqual(GirisKaydi.objects.filter(sonuc=GirisKaydi.ONAYLANDI).count(), 0)
        self.assertEqual(GirisKaydi.objects.count(), 4)

    def test_erken_gec_ve_iptal_edilmis_bilet(self):
        b1, b2 = self.bilet_al((0, 1))
        anahtar = self.kiosk_ac()
        # seans yarın: giriş henüz açılmadı
        self.assertEqual(self.kiosk_okut(anahtar, b1.bilet_no).json()["sonuc"], GirisKaydi.ERKEN)
        # iptal edilen bilet
        self.assertEqual(self.post(f"/api/biletler/{b2.id}/iptal/").status_code, 200)
        self.assertEqual(self.kiosk_okut(anahtar, b2.bilet_no).json()["sonuc"], GirisKaydi.IPTAL)
        # seans bitti
        self.seansi_tasi(-timedelta(hours=5))
        self.assertEqual(self.kiosk_okut(anahtar, b1.bilet_no).json()["sonuc"], GirisKaydi.GEC)
        b1.refresh_from_db()
        self.assertIsNone(b1.giris_zamani)

    def test_kiosk_anahtari_yetkisi_ve_cikis(self):
        anahtar = self.kiosk_ac()
        kiosk = Client()
        # anahtarsız veya yanlış anahtarla çalışmaz
        self.assertEqual(kiosk.post("/api/kiosk/dogrula/", {"kod": "x"}, content_type="application/json").status_code, 401)
        self.assertEqual(self.kiosk_okut("yanlis", "DC-AAAAAAAA").status_code, 401)
        # kiosk anahtarı yönetici işlemi yapamaz
        r = kiosk.get("/api/admin/girisler/", HTTP_X_KIOSK_ANAHTAR=anahtar)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(kiosk.get("/api/kiosk/durum/", HTTP_X_KIOSK_ANAHTAR=anahtar).json()["kiosk"]["ad"], "Salon önü 1")
        # yanlış çıkış şifresi (yönetici hesap şifresi de dahil) ile çıkılamaz
        for sifre in ("0000", self.sifre):
            r = kiosk.post("/api/kiosk/cikis/", {"sifre": sifre},
                           content_type="application/json", HTTP_X_KIOSK_ANAHTAR=anahtar)
            self.assertEqual(r.status_code, 403)
            self.assertEqual(r.json()["kod"], "sifre_yanlis")
        r = kiosk.post("/api/kiosk/cikis/", {"sifre": "4826"},
                       content_type="application/json", HTTP_X_KIOSK_ANAHTAR=anahtar)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(kiosk.get("/api/kiosk/durum/", HTTP_X_KIOSK_ANAHTAR=anahtar).status_code, 401)
        self.assertFalse(KioskCihazi.objects.get().aktif)
        # kısa çıkış şifresi kabul edilmez; şifrenin kendisi saklanmaz
        r = self.post("/api/admin/kiosklar/", {"ad": "Kısa", "cikis_sifresi": "12"}, self.admin_c)
        self.assertEqual(r.status_code, 400)
        self.assertNotIn("4826", KioskCihazi.objects.get(ad="Salon önü 1").cikis_sifresi)
        # yönetici olmayan kiosk açamaz; yönetici uzaktan kapatabilir
        self.giris()
        self.assertEqual(self.post("/api/admin/kiosklar/", {"ad": "X", "cikis_sifresi": "4826"}).status_code, 403)
        anahtar2 = self.kiosk_ac("Salon önü 2")
        k2 = KioskCihazi.objects.get(ad="Salon önü 2")
        self.assertEqual(self.post(f"/api/admin/kiosklar/{k2.id}/kapat/", {}, self.admin_c).status_code, 200)
        self.assertEqual(self.kiosk_okut(anahtar2, "DC-AAAAAAAA").status_code, 401)
        # anahtarın kendisi veritabanında saklanmaz
        self.assertNotIn(anahtar2, k2.anahtar_ozeti)

    def test_admin_giris_akisi_ve_ozet(self):
        b1, b2 = self.bilet_al((0, 1))
        self.seansi_tasi(timedelta(minutes=10))
        anahtar = self.kiosk_ac()
        self.kiosk_okut(anahtar, giris.qr_metni(b1))
        self.kiosk_okut(anahtar, giris.qr_metni(b1))
        r = self.admin_c.get("/api/admin/girisler/")
        self.assertEqual(r.status_code, 200)
        veri = r.json()
        self.assertEqual(veri["ozet"]["onaylanan"], 1)
        self.assertEqual(veri["ozet"]["reddedilen"], 1)
        self.assertEqual(veri["ozet"]["beklenen"], 2)
        self.assertEqual(veri["ozet"]["giren"], 1)
        self.assertEqual(veri["ozet"]["aktif_kiosk"], 1)
        ilk = veri["kayitlar"][0]                                   # en yeni üstte
        self.assertEqual(ilk["sonuc"], GirisKaydi.KULLANILMIS)
        self.assertEqual(ilk["kaynak"], "Kiosk · Salon önü 1")
        self.assertEqual(ilk["bilet"]["kisi"], "Ali Veli")
        self.assertEqual(len(self.admin_c.get("/api/admin/girisler/?sonuc=red").json()["kayitlar"]), 1)
        self.assertEqual(len(self.admin_c.get("/api/admin/girisler/?q=ali").json()["kayitlar"]), 2)
        # biletlerim: kullanıldı bilgisi
        biletler = {b["id"]: b for b in self.client.get("/api/biletler/").json()["aktif"]}
        self.assertTrue(biletler[b1.id]["kullanildi"])
        self.assertFalse(biletler[b1.id]["iptal_edilebilir"])
        # normal kullanıcı giriş kayıtlarını göremez
        self.assertEqual(self.client.get("/api/admin/girisler/").status_code, 403)

    def test_baskasinin_bilet_qr_kodu_alinamaz(self):
        (bilet,) = self.bilet_al()
        c2 = Client()
        self.giris(self.user2, c2)
        self.assertEqual(c2.get(f"/api/biletler/{bilet.id}/qr/").status_code, 404)
        self.assertEqual(Client().get(f"/api/biletler/{bilet.id}/qr/").status_code, 401)

    def test_kisa_qr_bicimi_ve_kucuk_harf(self):
        (bilet,) = self.bilet_al()
        self.seansi_tasi(timedelta(minutes=5))
        qr = giris.qr_metni(bilet)
        on_ek, no, imza = qr.split(":")
        self.assertEqual((on_ek, no, len(imza)), ("DCQ1", bilet.bilet_no, 16))
        self.assertTrue(imza.isupper() or imza.isalnum())
        # klavye düzeni yüzünden küçük harfe dönmüş QR da kabul edilir
        r = self.kiosk_okut(self.kiosk_ac(), qr.lower())
        self.assertTrue(r.json()["basarili"], r.content)

    def test_kiosk_yonetimi_duraklat_kapat_baslat_sil(self):
        r = self.post("/api/admin/kiosklar/", {"ad": "Salon önü 1", "cikis_sifresi": "4826"}, self.admin_c)
        veri = r.json()
        anahtar = veri["anahtar"]
        self.assertTrue(veri["kurulum_linki"].endswith("#kiosk-kur=" + anahtar))
        self.assertIn("<svg", veri["kurulum_qr"])
        kid = veri["kiosk"]["id"]
        (bilet,) = self.bilet_al()
        self.seansi_tasi(timedelta(minutes=5))
        # duraklat: kiosk bilet okutamaz, durumunu görür
        r = self.post(f"/api/admin/kiosklar/{kid}/duraklat/", {"durum": True}, self.admin_c)
        self.assertEqual(r.json()["kiosk"]["durum"], "duraklatildi")
        r = self.kiosk_okut(anahtar, bilet.bilet_no)
        self.assertEqual((r.status_code, r.json()["kod"]), (423, "kiosk_duraklatildi"))
        self.assertTrue(Client().get("/api/kiosk/durum/", HTTP_X_KIOSK_ANAHTAR=anahtar).json()["kiosk"]["duraklatildi"])
        self.assertFalse(GirisKaydi.objects.exists())
        # devam ettir
        self.post(f"/api/admin/kiosklar/{kid}/duraklat/", {"durum": False}, self.admin_c)
        self.assertTrue(self.kiosk_okut(anahtar, bilet.bilet_no).json()["basarili"])
        # kapat → eski anahtar çalışmaz; başlat → yeni anahtar çalışır
        self.post(f"/api/admin/kiosklar/{kid}/kapat/", {}, self.admin_c)
        self.assertEqual(self.kiosk_okut(anahtar, "DC-AAAAAAAA").status_code, 401)
        self.assertEqual(self.post(f"/api/admin/kiosklar/{kid}/duraklat/", {"durum": True}, self.admin_c).status_code, 409)
        r = self.post(f"/api/admin/kiosklar/{kid}/ac/", {}, self.admin_c)
        yeni = r.json()["anahtar"]
        self.assertNotEqual(yeni, anahtar)
        self.assertEqual(self.kiosk_okut(anahtar, "DC-AAAAAAAA").status_code, 401)
        self.assertEqual(self.kiosk_okut(yeni, "DC-AAAAAAAA").status_code, 200)
        self.assertEqual(self.post(f"/api/admin/kiosklar/{kid}/ac/", {}, self.admin_c).status_code, 409)
        # sil → listeden çıkar, cihaz çalışmaz, giriş kayıtları kiosk adıyla kalır
        self.assertEqual(self.admin_c.delete(f"/api/admin/kiosklar/{kid}/").status_code, 200)
        self.assertEqual(self.admin_c.get("/api/admin/kiosklar/").json()["kiosklar"], [])
        self.assertEqual(self.kiosk_okut(yeni, "DC-AAAAAAAA").status_code, 401)
        kayit = self.admin_c.get("/api/admin/girisler/").json()["kayitlar"][-1]
        self.assertEqual(kayit["kaynak"], "Kiosk · Salon önü 1")
        self.assertEqual(self.admin_c.delete(f"/api/admin/kiosklar/{kid}/").status_code, 404)
        # normal kullanıcı yönetemez
        self.giris()
        self.assertEqual(self.client.delete(f"/api/admin/kiosklar/{kid}/").status_code, 403)

    def test_ebilet_pdf_tek_belgede_tum_koltuklar(self):
        mail.outbox.clear()
        b1, b2, b3 = self.bilet_al((0, 1, 2))
        # onay e-postasında e-bilet ve fatura ekli
        ekler = [ad for m in mail.outbox for ad, _, _ in m.attachments]
        self.assertTrue(any(ad.startswith("e-bilet-") for ad in ekler), ekler)
        self.assertTrue(any(ad.startswith("fatura-") for ad in ekler), ekler)
        r = self.client.get(f"/api/biletler/{b2.id}/e-bilet/")
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn(b2.siparis.siparis_no, r["Content-Disposition"])
        # iptal edilen bilet e-bilette yer almaz ama belge yine üretilir
        self.assertEqual(self.post(f"/api/biletler/{b3.id}/iptal/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/biletler/{b1.id}/e-bilet/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/biletler/{b3.id}/e-bilet/").status_code, 404)
        # başkası indiremez
        c2 = Client()
        self.giris(self.user2, c2)
        self.assertEqual(c2.get(f"/api/biletler/{b1.id}/e-bilet/").status_code, 404)

    def test_sahte_alan_adina_eposta_gonderilmez(self):
        # demo hesapları (admin@duckcine.local) Gmail'den "Adres bulunamadı" iadesi almasın
        self.user.email = "admin@duckcine.local"
        self.user.save(update_fields=["email"])
        mail.outbox.clear()
        self.bilet_al()
        self.assertEqual([m.to for m in mail.outbox], [])
        from core.emails import gercek_adres_mi
        self.assertTrue(gercek_adres_mi("ornek.kisi@gmail.com"))
        for adres in ("a@duckcine.local", "b@x.test", "c@site.example", "d@localhost", ""):
            self.assertFalse(gercek_adres_mi(adres), adres)

    def test_kaldirilan_kayitlar_arsivi_geri_al_ve_kalici_sil(self):
        anahtar = self.kiosk_ac()
        for _ in range(3):
            self.kiosk_okut(anahtar, "DC-ZZZZZZZZ")
        r = self.post("/api/admin/girisler/temizle/", {"gun": timezone.localdate().isoformat()}, self.admin_c)
        self.assertEqual(r.json()["kaldirilan"], 3)
        akis = self.admin_c.get("/api/admin/girisler/").json()
        self.assertEqual((len(akis["kayitlar"]), akis["kaldirilan"]), (0, 3))
        self.assertEqual(akis["ozet"]["reddedilen"], 3)                 # günün istatistiği değişmez
        arsiv = self.admin_c.get("/api/admin/girisler/kaldirilan/").json()
        self.assertEqual((arsiv["toplam"], arsiv["gunler"][0]["adet"]), (3, 3))
        self.assertTrue(arsiv["kayitlar"][0]["kaldirma"])
        # biri geri alınır → canlı akışta görünür
        bir = arsiv["kayitlar"][0]["id"]
        self.assertEqual(self.post("/api/admin/girisler/geri-al/", {"idler": [bir]}, self.admin_c).json()["geri_alinan"], 1)
        self.assertEqual(len(self.admin_c.get("/api/admin/girisler/").json()["kayitlar"]), 1)
        # kalıcı sil sadece arşivdekileri siler
        r = self.post("/api/admin/girisler/kalici-sil/", {"hepsi": True}, self.admin_c)
        self.assertEqual(r.json()["silinen"], 2)
        self.assertEqual(GirisKaydi.objects.count(), 1)
        self.assertEqual(self.post("/api/admin/girisler/kalici-sil/", {}, self.admin_c).status_code, 400)
        # normal kullanıcı erişemez
        self.giris()
        self.assertEqual(self.client.get("/api/admin/girisler/kaldirilan/").status_code, 403)
        self.assertEqual(self.post("/api/admin/girisler/kalici-sil/", {"hepsi": True}).status_code, 403)

    def test_otomatik_silme_24_saat(self):
        anahtar = self.kiosk_ac()
        self.kiosk_okut(anahtar, "DC-ZZZZZZZZ")
        self.kiosk_okut(anahtar, "DC-YYYYYYYY")
        self.post("/api/admin/girisler/temizle/", {"gun": timezone.localdate().isoformat()}, self.admin_c)
        eski = GirisKaydi.objects.order_by("id").first()
        GirisKaydi.objects.filter(pk=eski.pk).update(kaldirma=timezone.now() - timedelta(hours=25))
        # ayar kapalıyken silinmez
        self.assertEqual(self.admin_c.get("/api/admin/girisler/kaldirilan/").json()["toplam"], 2)
        r = self.post("/api/admin/girisler/ayar/", {"otomatik_sil": True}, self.admin_c)
        self.assertTrue(r.json()["ayar"]["otomatik_sil"])
        veri = self.admin_c.get("/api/admin/girisler/kaldirilan/").json()
        self.assertEqual((veri["toplam"], veri["ayar"]["otomatik_sil"]), (1, True))
        self.assertFalse(GirisKaydi.objects.filter(pk=eski.pk).exists())
        # bilet "kullanıldı" bilgisi kayıt silinse de biletin üzerinde kalır (kayıt yalnızca log'dur)
        from django.core.management import call_command
        import io
        call_command("giris_temizle", "--hepsi", stdout=io.StringIO())
        self.assertFalse(GirisKaydi.objects.filter(kaldirildi=True).exists())
