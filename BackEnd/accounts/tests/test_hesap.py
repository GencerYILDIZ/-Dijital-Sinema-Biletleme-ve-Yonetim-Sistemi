import re

from django.core import mail
from django.test import Client

from accounts.models import Kullanici
from core.tests.yardimci import ApiTestCase


def son_kod():
    return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)


class UyelikTestleri(ApiTestCase):
    def test_kayit_dogrulama_ve_otomatik_giris(self):
        r = self.post("/api/auth/kayit/", {
            "ad_soyad": "Zeynep Ak", "email": "Zeynep@Test.com", "sifre": "CokGizli!123", "sifre_tekrar": "CokGizli!123",
            "kvkk_onay": True, "sozlesme_onay": True,
        })
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()["dogrulama_gerekli"])
        u = Kullanici.objects.get(email="zeynep@test.com")
        self.assertFalse(u.email_dogrulandi)
        self.assertNotEqual(u.password, "CokGizli!123")  # hash'li

        self.assertEqual(self.post("/api/auth/dogrula/", {"kod": "000000"}).status_code, 400)
        r = self.post("/api/auth/dogrula/", {"kod": son_kod()})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(self.client.get("/api/auth/ben/").json()["giris_yapti"])

    def test_kayit_kvkk_onaysiz_ve_zayif_sifre(self):
        r = self.post("/api/auth/kayit/", {"ad_soyad": "A", "email": "a@b.com", "sifre": "x", "sifre_tekrar": "x"})
        self.assertEqual(r.json()["kod"], "onay_gerekli")
        r = self.post("/api/auth/kayit/", {"ad_soyad": "A", "email": "a@b.com", "sifre": "123", "sifre_tekrar": "123",
                                          "kvkk_onay": True, "sozlesme_onay": True})
        self.assertEqual(r.json()["kod"], "zayif_sifre")

    def test_giris_email_ve_kullanici_adi(self):
        r = self.post("/api/auth/giris/", {"kimlik": "ALI@test.com", "sifre": self.sifre})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["kullanici"]["ad_soyad"], "Ali Veli")
        self.post("/api/auth/cikis/")
        r = self.post("/api/auth/giris/", {"kimlik": "ali", "sifre": self.sifre})
        self.assertEqual(r.status_code, 200)
        r = self.post("/api/auth/giris/", {"kimlik": "ali", "sifre": "yanlis"})
        self.assertEqual(r.status_code, 401)

    def test_iki_fa_akisi(self):
        self.user.iki_fa_aktif = True
        self.user.save()
        r = self.post("/api/auth/giris/", {"kimlik": "ali", "sifre": self.sifre})
        self.assertTrue(r.json()["iki_fa_gerekli"])
        self.assertFalse(self.client.get("/api/auth/ben/").json()["giris_yapti"])
        r = self.post("/api/auth/2fa/", {"kod": son_kod()})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(self.client.get("/api/auth/ben/").json()["giris_yapti"])

    def test_iki_fa_cok_hatali_deneme_kodu_yakar(self):
        self.user.iki_fa_aktif = True
        self.user.save()
        self.post("/api/auth/giris/", {"kimlik": "ali", "sifre": self.sifre})
        kod = son_kod()
        for _ in range(5):
            self.post("/api/auth/2fa/", {"kod": "999999" if kod != "999999" else "111111"})
        r = self.post("/api/auth/2fa/", {"kod": kod})
        self.assertEqual(r.status_code, 400)

    def test_giris_rate_limit(self):
        for _ in range(5):
            self.post("/api/auth/giris/", {"kimlik": "ali", "sifre": "yanlis"})
        r = self.post("/api/auth/giris/", {"kimlik": "ali", "sifre": self.sifre})
        self.assertEqual(r.status_code, 429)

    def test_csrf_zorunlu(self):
        c = Client(enforce_csrf_checks=True)
        r = self.post("/api/auth/giris/", {"kimlik": "ali", "sifre": self.sifre}, client=c)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["kod"], "csrf")
        c.get("/api/auth/csrf/")
        token = c.cookies["csrftoken"].value
        r = c.post("/api/auth/giris/", data='{"kimlik":"ali","sifre":"%s"}' % self.sifre,
                   content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 200, r.content)

    def test_profil_sifre_ve_2fa_ayar(self):
        self.giris()
        r = self.post("/api/auth/profil/", {"ad_soyad": "Ali Yeni", "avatar": "kedi3"}, method="patch")
        self.assertEqual(r.json()["kullanici"]["avatar"], "kedi3")
        r = self.post("/api/auth/sifre-degistir/", {"eski_sifre": self.sifre, "yeni_sifre": "YeniSifre!987",
                                                    "yeni_sifre_tekrar": "YeniSifre!987"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(self.client.get("/api/auth/ben/").json()["giris_yapti"])  # oturum açık kalır
        r = self.post("/api/auth/2fa-ayar/", {"aktif": True, "sifre": "YeniSifre!987"})
        self.assertTrue(r.json()["kod_gonderildi"])
        r = self.post("/api/auth/2fa-ayar/", {"aktif": True, "kod": son_kod()})
        self.assertTrue(r.json()["iki_fa_aktif"])

    def test_sifre_sifirlama(self):
        r = self.post("/api/auth/sifre-sifirla/", {"email": "yok@test.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.post("/api/auth/sifre-sifirla/", {"email": "ali@test.com"})
        link = re.search(r"sifre_sifirla=([^&\s]+)&token=(\S+)", mail.outbox[-1].body)
        r = self.post("/api/auth/sifre-sifirla/onay/", {"uid": link.group(1), "token": link.group(2),
                                                       "sifre": "Sifirlandi!55", "sifre_tekrar": "Sifirlandi!55"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.post("/api/auth/giris/", {"kimlik": "ali", "sifre": "Sifirlandi!55"}).status_code, 200)

    def test_bildirimler(self):
        from accounts.models import Bildirim
        self.giris()
        b1 = Bildirim.gonder(self.user, "A", "a")
        Bildirim.gonder(self.user, "B", "b")
        r = self.client.get("/api/bildirimler/")
        self.assertEqual(r.json()["okunmamis"], 2)
        self.post("/api/bildirimler/okundu/", {"id": b1.id})
        self.assertEqual(self.client.get("/api/bildirimler/").json()["okunmamis"], 1)
        self.client.delete(f"/api/bildirimler/{b1.id}/")
        self.client.delete("/api/bildirimler/")
        self.assertEqual(self.client.get("/api/bildirimler/").json()["bildirimler"], [])

    def test_her_islem_icin_ayri_eposta(self):
        # 1) Kayıt → e-posta doğrulama e-postası
        self.post("/api/auth/kayit/", {"ad_soyad": "Can Su", "email": "can@test.com", "sifre": "CokGizli!123",
                                      "sifre_tekrar": "CokGizli!123", "kvkk_onay": True, "sozlesme_onay": True})
        self.assertIn("E-posta doğrulama kodunuz", mail.outbox[-1].subject)
        self.assertEqual(mail.outbox[-1].to, ["can@test.com"])          # alıcı: kullanıcının kendi adresi
        self.post("/api/auth/dogrula/", {"kod": son_kod()})
        self.assertIn("hoş geldin", mail.outbox[-1].subject)
        # 2) Şifre değiştir → güvenlik bildirimi
        self.post("/api/auth/sifre-degistir/", {"eski_sifre": "CokGizli!123", "yeni_sifre": "YeniGizli!456",
                                                "yeni_sifre_tekrar": "YeniGizli!456"})
        self.assertIn("Şifreniz değiştirildi", mail.outbox[-1].subject)
        # 3) 2FA aç → bildirim; çıkış + giriş → 2FA giriş kodu e-postası
        self.post("/api/auth/2fa-ayar/", {"aktif": True, "sifre": "YeniGizli!456"})
        self.assertIn("İki adımlı doğrulamayı açma kodunuz", mail.outbox[-1].subject)
        self.post("/api/auth/2fa-ayar/", {"aktif": True, "kod": son_kod()})
        self.assertIn("İki adımlı doğrulama açıldı", mail.outbox[-1].subject)
        self.post("/api/auth/cikis/")
        self.post("/api/auth/giris/", {"kimlik": "can@test.com", "sifre": "YeniGizli!456"})
        self.assertIn("Giriş doğrulama kodunuz", mail.outbox[-1].subject)
        self.assertIn("iki adımlı doğrulama", mail.outbox[-1].alternatives[0][0])
        # 4) Şifremi unuttum → sıfırlama bağlantısı; sıfırlayınca → "sıfırlandı" bildirimi
        self.post("/api/auth/sifre-sifirla/", {"email": "can@test.com"})
        self.assertIn("Şifre sıfırlama isteği", mail.outbox[-1].subject)
        link = re.search(r"sifre_sifirla=([^&\s]+)&token=(\S+)", mail.outbox[-1].body)
        self.post("/api/auth/sifre-sifirla/onay/", {"uid": link.group(1), "token": link.group(2),
                                                   "sifre": "EnYeni!789x", "sifre_tekrar": "EnYeni!789x"})
        self.assertIn("Şifreniz sıfırlandı", mail.outbox[-1].subject)
        konular = [m.subject for m in mail.outbox]
        self.assertEqual(len(konular), len(set(konular)))  # hepsi farklı e-posta

    def test_eposta_gitmezse_uyari(self):
        from unittest import mock
        with mock.patch("core.emails.EmailMultiAlternatives.send", side_effect=OSError("smtp kapalı")):
            r = self.post("/api/auth/kayit/", {"ad_soyad": "X Y", "email": "x@test.com", "sifre": "CokGizli!123",
                                              "sifre_tekrar": "CokGizli!123", "kvkk_onay": True, "sozlesme_onay": True})
        self.assertFalse(r.json()["email_gonderildi"])
        self.assertIn("gönderilemedi", r.json()["uyari"])

    def test_giris_gerekli_uclar_401(self):
        for url in ["/api/biletler/", "/api/kartlar/", "/api/bildirimler/"]:
            self.assertEqual(self.client.get(url).status_code, 401, url)


class IkiFaAyarTestleri(ApiTestCase):
    """2FA'yı hiç açmamış / kapatmış kullanıcı Hesap Ayarları'ndan tekrar açabilmeli."""

    def test_ac_kapat_tekrar_ac_ve_giriste_kod_iste(self):
        self.giris()
        url = "/api/auth/2fa-ayar/"
        # Şifresiz → anlaşılır hata, şifre alanı işaretli
        r = self.post(url, {"aktif": True})
        self.assertEqual(r.status_code, 400)
        self.assertIn("sifre", r.json()["alanlar"])
        # Yanlış şifre
        self.assertEqual(self.post(url, {"aktif": True, "sifre": "yanlis"}).status_code, 400)
        # Doğru şifre → kod gider, henüz açılmaz
        r = self.post(url, {"aktif": True, "sifre": self.sifre}).json()
        self.assertTrue(r["kod_gonderildi"])
        self.user.refresh_from_db()
        self.assertFalse(self.user.iki_fa_aktif)
        # Yanlış kod
        self.assertEqual(self.post(url, {"aktif": True, "kod": "000000"}).status_code, 400)
        # Doğru kod → açılır
        r = self.post(url, {"aktif": True, "kod": son_kod()}).json()
        self.assertTrue(r["iki_fa_aktif"])
        # Kapat
        r = self.post(url, {"aktif": False, "sifre": self.sifre}).json()
        self.assertFalse(r["iki_fa_aktif"])
        # Tekrar aç
        self.post(url, {"aktif": True, "sifre": self.sifre})
        self.assertTrue(self.post(url, {"aktif": True, "kod": son_kod()}).json()["iki_fa_aktif"])
        # Çıkış → giriş artık kod ister
        self.post("/api/auth/cikis/")
        r = self.post("/api/auth/giris/", {"kimlik": "ali@test.com", "sifre": self.sifre}).json()
        self.assertTrue(r["iki_fa_gerekli"])

    def test_giris_kodu_2fa_acma_kodu_yerine_gecmez(self):
        self.giris()
        self.post("/api/auth/2fa-ayar/", {"aktif": True, "sifre": self.sifre})
        kod = son_kod()
        from accounts.models import DogrulamaKodu
        ok_, _ = DogrulamaKodu.dogrula(self.user, DogrulamaKodu.AMAC_GIRIS, kod)
        self.assertFalse(ok_)
