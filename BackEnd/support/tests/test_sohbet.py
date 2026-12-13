from django.core import mail

from accounts.models import Bildirim
from core.tests.yardimci import ApiTestCase
from support.models import DestekMesaji, DestekYaniti


class DestekSohbetTestleri(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.user2
        self.admin.is_staff = True
        self.admin.save()

    def _talep_ac(self):
        self.giris(self.user)
        r = self.post("/api/destek/", {"konu": "Fatura gelmedi", "mesaj": "Dün bilet aldım ama fatura e-postası gelmedi."})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def test_talep_otomatik_ilk_mesaj_ve_bildirim(self):
        tid = self._talep_ac()
        r = self.client.get(f"/api/destek/taleplerim/{tid}/").json()
        self.assertEqual(len(r["mesajlar"]), 2)
        self.assertEqual(r["mesajlar"][0]["yazan"], "kullanici")
        oto = r["mesajlar"][1]
        self.assertEqual(oto["yazan"], "sistem")
        self.assertIn("1–2 iş günü", oto["metin"])
        self.assertIn("Sabrınız için", oto["metin"])
        b = Bildirim.objects.filter(kullanici=self.user, hedef=f"destek:{tid}")
        self.assertEqual(b.count(), 1)

    def test_admin_yaniti_bildirim_eposta_ve_kullanici_cevabi(self):
        tid = self._talep_ac()
        self.giris(self.admin)
        mail.outbox.clear()
        r = self.post(f"/api/admin/destek/{tid}/yanit/", {"metin": "Faturanızı tekrar gönderdik, kontrol eder misiniz?"})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()["eposta_gonderildi"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("DST-", mail.outbox[0].subject)
        self.assertEqual(DestekMesaji.objects.get(pk=tid).durum, "inceleniyor")
        bil = Bildirim.objects.filter(kullanici=self.user, hedef=f"destek:{tid}").order_by("-id").first()
        self.assertEqual(bil.baslik, "Destek ekibi talebinizi yanıtladı")

        # Kullanıcı listesinde okunmamış yanıt görünür, sohbeti açınca okunur
        self.giris(self.user)
        liste = self.client.get("/api/destek/taleplerim/").json()
        self.assertEqual(liste["talepler"][0]["okunmamis"], 1)
        self.client.get(f"/api/destek/taleplerim/{tid}/")
        self.assertEqual(self.client.get("/api/destek/taleplerim/").json()["talepler"][0]["okunmamis"], 0)
        self.assertFalse(Bildirim.objects.filter(kullanici=self.user, hedef=f"destek:{tid}", okundu=False).exists())

        # Kullanıcı cevaplar → admin tarafında okunmamış
        r = self.post(f"/api/destek/taleplerim/{tid}/", {"metin": "Geldi, teşekkürler!"})
        self.assertEqual(r.status_code, 200, r.content)
        self.giris(self.admin)
        self.assertEqual(self.client.get("/api/admin/destek/").json()["okunmamis"], 1)
        r = self.client.get(f"/api/admin/destek/{tid}/").json()
        self.assertEqual([m["yazan"] for m in r["mesajlar"]], ["kullanici", "sistem", "destek", "kullanici"])
        self.assertEqual(r["mesajlar"][2]["yazar_adi"], "Ayşe Kaya")                 # admin hangi yöneticinin yazdığını görür
        self.giris(self.user)
        km = self.client.get(f"/api/destek/taleplerim/{tid}/").json()["mesajlar"]
        self.assertNotIn("yazar_adi", km[2])                                        # kullanıcıya yönetici adı gitmez
        self.assertEqual(km[2]["ad"], "DuckCine Destek")
        self.giris(self.admin)
        self.assertEqual(self.client.get("/api/admin/destek/").json()["okunmamis"], 0)

    def test_cozuldu_olarak_yanit_ve_yeniden_acilma(self):
        tid = self._talep_ac()
        self.giris(self.admin)
        self.post(f"/api/admin/destek/{tid}/yanit/", {"metin": "Çözüldü.", "cozuldu": True})
        self.assertEqual(DestekMesaji.objects.get(pk=tid).durum, "cozuldu")
        self.giris(self.user)
        self.post(f"/api/destek/taleplerim/{tid}/", {"metin": "Yine olmadı."})
        self.assertEqual(DestekMesaji.objects.get(pk=tid).durum, "inceleniyor")

    def test_baskasinin_talebini_goremez(self):
        tid = self._talep_ac()
        from django.contrib.auth import get_user_model
        diger = get_user_model().objects.create_user(username="x", email="x@t.com", password="Sifre!2026xx", ad_soyad="X Y")
        self.giris(diger)
        self.assertEqual(self.client.get(f"/api/destek/taleplerim/{tid}/").status_code, 404)
        self.assertEqual(self.post(f"/api/destek/taleplerim/{tid}/", {"metin": "merhaba"}).status_code, 404)
        self.assertEqual(self.post(f"/api/admin/destek/{tid}/yanit/", {"metin": "x"}).status_code, 403)

    def test_misafir_talebi_eposta_ile_yanitlanir(self):
        r = self.post("/api/destek/", {"konu": "Soru", "mesaj": "Grup indirimi var mı acaba?", "ad": "Misafir Kişi", "email": "m@t.com"})
        tid = r.json()["id"]
        self.assertEqual(DestekYaniti.objects.filter(talep_id=tid, yazan="sistem").count(), 1)
        self.giris(self.admin)
        mail.outbox.clear()
        self.post(f"/api/admin/destek/{tid}/yanit/", {"metin": "10 kişi üzeri %10 indirim var."})
        self.assertEqual(mail.outbox[0].to, ["m@t.com"])
