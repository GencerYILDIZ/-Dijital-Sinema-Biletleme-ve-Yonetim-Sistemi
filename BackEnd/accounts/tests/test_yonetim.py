from django.contrib.auth import get_user_model

from core.tests.yardimci import ApiTestCase
from orders.models import Bilet, Siparis


class KullaniciYonetimTestleri(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_user(
            username="yonetici", email="y@test.com", password=self.sifre, ad_soyad="Yönetici Kişi", is_staff=True
        )

    def test_liste_arama_ve_sayilar(self):
        self.giris(self.user)
        self.satin_al((0, 1))                        # 2 bilet, 400 ₺
        self.giris(self.admin)
        r = self.client.get("/api/admin/kullanicilar/?q=ali").json()
        self.assertEqual(len(r["kullanicilar"]), 1)
        u = r["kullanicilar"][0]
        self.assertEqual(u["bilet_sayisi"], 2)
        self.assertEqual(u["harcama"], 400.0)
        self.assertEqual(self.client.get("/api/admin/kullanicilar/?rol=admin").json()["kullanicilar"][0]["id"], self.admin.id)
        d = self.client.get(f"/api/admin/kullanicilar/{self.user.id}/").json()["kullanici"]
        self.assertEqual(len(d["siparisler"]), 1)

    def test_yetkisiz(self):
        self.giris(self.user)
        self.assertEqual(self.client.get("/api/admin/kullanicilar/").status_code, 403)

    def test_guncelle_ve_kendini_koruma(self):
        self.giris(self.admin)
        r = self.post(f"/api/admin/kullanicilar/{self.user.id}/", {"ad_soyad": "Ali Yeni", "admin": True, "aktif": False}, method="patch")
        self.assertEqual(r.status_code, 200, r.content)
        self.user.refresh_from_db()
        self.assertEqual((self.user.ad_soyad, self.user.is_staff, self.user.is_active), ("Ali Yeni", True, False))
        r = self.post(f"/api/admin/kullanicilar/{self.user.id}/", {"email": "ayse@test.com"}, method="patch")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.post(f"/api/admin/kullanicilar/{self.admin.id}/", {"admin": False}, method="patch").status_code, 409)
        self.assertEqual(self.post(f"/api/admin/kullanicilar/{self.admin.id}/", {"aktif": False}, method="patch").status_code, 409)
        self.assertEqual(self.client.delete(f"/api/admin/kullanicilar/{self.admin.id}/").status_code, 409)

    def test_satisli_kullaniciyi_sil(self):
        self.giris(self.user)
        self.satin_al((0,))
        self.giris(self.admin)
        r = self.client.delete(f"/api/admin/kullanicilar/{self.user.id}/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(get_user_model().objects.filter(pk=self.user.id).exists())
        self.assertFalse(Siparis.objects.exists())
        self.assertFalse(Bilet.objects.exists())

    def test_sifre_sifirlama_epostasi(self):
        from django.core import mail
        self.giris(self.admin)
        r = self.post(f"/api/admin/kullanicilar/{self.user.id}/sifre-sifirla/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(mail.outbox[-1].to, ["ali@test.com"])


class CevrimiciTestleri(ApiTestCase):
    """Admin › Kullanıcılar: çevrimiçi / çevrimdışı üye sayısı."""

    def setUp(self):
        super().setUp()
        self.user2.is_staff = True
        self.user2.save()

    def test_cevrimici_cevrimdisi_sayisi(self):
        from datetime import timedelta

        from django.contrib.auth import get_user_model
        from django.test import Client
        from django.utils import timezone

        User = get_user_model()
        # Ali siteyi kullanıyor (ayrı tarayıcı gibi ayrı istemci)
        ali = Client()
        ali.force_login(self.user)
        ali.get("/api/bildirimler/")
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.son_gorulme)

        self.giris(self.user2)
        r = self.client.get("/api/admin/kullanicilar/").json()
        self.assertEqual(r["sayilar"]["cevrimici"], 2)          # Ali + listeye bakan yönetici
        self.assertEqual(r["sayilar"]["cevrimdisi"], 0)
        satir = next(u for u in r["kullanicilar"] if u["id"] == self.user.id)
        self.assertTrue(satir["cevrimici"])

        # Ali çıkış yapınca hemen çevrimdışı olur
        ali.post("/api/auth/cikis/", content_type="application/json")
        r = self.client.get("/api/admin/kullanicilar/?durum=cevrimdisi").json()
        self.assertEqual([u["id"] for u in r["kullanicilar"]], [self.user.id])
        self.assertEqual(r["sayilar"]["cevrimici"], 1)
        self.user.refresh_from_db()
        self.assertLess((timezone.now() - self.user.son_gorulme).total_seconds(), 10)   # son görülme gerçek zaman
        # Tekrar giriş yapınca yine çevrimiçi olur
        ali.force_login(self.user)
        ali.get("/api/bildirimler/")
        self.assertEqual(self.client.get("/api/admin/kullanicilar/").json()["sayilar"]["cevrimici"], 2)
        ali.post("/api/auth/cikis/", content_type="application/json")

        # Uzun süre işlem yapmayan kullanıcı da çevrimdışı sayılır
        User.objects.filter(pk=self.user.pk).update(son_gorulme=timezone.now() - timedelta(minutes=10))
        r = self.client.get("/api/admin/kullanicilar/?durum=cevrimici").json()
        self.assertEqual([u["id"] for u in r["kullanicilar"]], [self.user2.id])
