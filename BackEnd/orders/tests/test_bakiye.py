"""Site bakiyesi: iptal ücreti bakiyeye döner, sonraki alımlarda (tamamı veya bir kısmı) kullanılır."""

from decimal import Decimal

from django.core import mail

from core.tests.yardimci import ApiTestCase
from orders.bakiye import bakiye
from orders.models import BakiyeHareketi, Bilet, Fatura, Siparis


class BakiyeTestleri(ApiTestCase):
    def ode(self, koltuk_idx, **ek):
        r = self.rezerve(koltuk_idx)
        self.assertEqual(r.status_code, 201, r.content)
        govde = {"siparis_no": r.json()["siparis"]["siparis_no"], "on_bilgilendirme_onay": True, "mesafeli_satis_onay": True, **ek}
        return self.post("/api/odeme/", govde)

    def iptal_et(self, koltuk_idx=(0,)):
        veri = self.satin_al(koltuk_idx)
        for b in veri["biletler"]:
            r = self.post(f"/api/biletler/{b['id']}/iptal/")
            self.assertEqual(r.status_code, 200, r.content)
        return r

    def test_iptal_ucreti_site_bakiyesine_doner(self):
        self.giris()
        r = self.iptal_et((0,))
        self.assertIn("site bakiyenize", r.json()["mesaj"])
        self.assertEqual(r.json()["bakiye"], 200.0)
        self.assertEqual(bakiye(self.user), Decimal("200.00"))
        h = BakiyeHareketi.objects.get()
        self.assertEqual((h.tur, h.tutar), (BakiyeHareketi.IADE, Decimal("200.00")))
        self.assertEqual(Siparis.objects.get().iade_islem_no, "BAKIYE")       # karta iade yapılmadı
        self.assertEqual(self.client.get("/api/auth/ben/").json()["kullanici"]["bakiye"], 200.0)
        veri = self.client.get("/api/bakiye/").json()
        self.assertEqual(veri["bakiye"], 200.0)
        self.assertEqual(veri["hareketler"][0]["tur"], "iade")
        iptal_postasi = next(m for m in mail.outbox if "iptal" in m.subject.lower())
        html = iptal_postasi.alternatives[0][0]
        for metin in (iptal_postasi.body, html):
            self.assertIn("iade edilmez", metin)                 # karta/bankaya iade yok uyarısı
            self.assertIn("Kullanım Sözleşmesi", metin)
            self.assertNotIn("kartınıza gönderildi", metin)
        # sözleşmelerde açıkça yazıyor
        kullanim = self.client.get("/api/yasal/kullanim/").json()
        self.assertIn("YALNIZCA SİTE BAKİYESİ", str(kullanim))

    def test_bakiyenin_tamamiyla_kartsiz_odeme(self):
        self.giris()
        self.iptal_et((0,))
        r = self.ode((1,), bakiye_kullan=True)
        self.assertEqual(r.status_code, 200, r.content)
        s = Siparis.objects.get(siparis_no=r.json()["siparis"]["siparis_no"])
        self.assertEqual((s.durum, s.saglayici, s.bakiye_tutari), (Siparis.ODENDI, "bakiye", Decimal("200.00")))
        self.assertEqual(bakiye(self.user), Decimal("0.00"))
        self.assertEqual(Bilet.objects.filter(siparis=s, durum=Bilet.SATILDI).count(), 1)
        self.assertTrue(Fatura.objects.filter(siparis=s).exists())

    def test_bakiye_yetmezse_kalan_karttan_cekilir(self):
        self.giris()
        self.iptal_et((0,))                                   # bakiye 200
        r = self.ode((1, 2), bakiye_kullan=True, kart_token=self.kart_token())   # tutar 400
        self.assertEqual(r.status_code, 200, r.content)
        s = Siparis.objects.get(siparis_no=r.json()["siparis"]["siparis_no"])
        self.assertEqual((s.bakiye_tutari, s.tutar), (Decimal("200.00"), Decimal("400.00")))
        self.assertEqual(s.kart_son4, "4242")
        self.assertEqual(bakiye(self.user), Decimal("0.00"))

    def test_bakiye_yetmez_ve_kart_yoksa_odeme_alinmaz(self):
        self.giris()
        self.iptal_et((0,))
        r = self.ode((1, 2), bakiye_kullan=True)
        self.assertEqual((r.status_code, r.json()["kod"]), (400, "kart_yok"))
        self.assertEqual(bakiye(self.user), Decimal("200.00"))

    def test_istenmezse_bakiye_kullanilmaz(self):
        self.giris()
        self.iptal_et((0,))
        r = self.ode((1,), kart_token=self.kart_token())
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(bakiye(self.user), Decimal("200.00"))

    def test_reddedilen_kartta_bakiye_dusmez(self):
        self.giris()
        self.iptal_et((0,))
        r = self.ode((1, 2), bakiye_kullan=True, kart_token=self.kart_token("4000000000000002"))
        self.assertNotEqual(r.status_code, 200)
        self.assertEqual(bakiye(self.user), Decimal("200.00"))

    def test_baskasinin_bakiyesi_gorulmez_giris_gerekir(self):
        self.assertEqual(self.client.get("/api/bakiye/").status_code, 401)
        self.giris()
        self.iptal_et((0,))
        from django.test import Client
        c2 = Client()
        self.giris(self.user2, c2)
        self.assertEqual(c2.get("/api/bakiye/").json()["bakiye"], 0.0)
