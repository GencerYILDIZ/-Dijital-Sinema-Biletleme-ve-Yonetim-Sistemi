import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from cinema.models import Etiket, Film, Salon, Seans, Tur


class ApiTestCase(TestCase):
    def setUp(self):
        cache.clear()  # rate limit sayaçları testler arasında sıfırlansın
        self.salon = Salon.objects.create(ad="Salon T", sira_sayisi=3, sira_basi_koltuk=4)
        self.film = Film.objects.create(ad="Test Filmi", sure_dk=100, yas_siniri=13, puan=Decimal("7.5"))
        self.film.turler.add(Tur.objects.create(ad="Komedi"))
        self.film.etiketler.add(*Etiket.objects.filter(slug__in=["gulmek", "arkadas"]))
        self.seans = Seans.objects.create(
            film=self.film, salon=self.salon, baslangic=timezone.now() + timedelta(days=1), fiyat=Decimal("200.00")
        )
        self.koltuklar = list(self.salon.koltuklar.order_by("sira", "numara"))
        User = get_user_model()
        self.sifre = "GucluSifre!2026"
        self.user = User.objects.create_user(
            username="ali", email="ali@test.com", password=self.sifre, ad_soyad="Ali Veli", email_dogrulandi=True
        )
        self.user2 = User.objects.create_user(
            username="ayse", email="ayse@test.com", password=self.sifre, ad_soyad="Ayşe Kaya", email_dogrulandi=True
        )

    # --- yardımcılar ---
    def post(self, url, data=None, client=None, method="post"):
        c = client or self.client
        return getattr(c, method)(url, data=json.dumps(data or {}), content_type="application/json")

    def giris(self, user=None, client=None):
        (client or self.client).force_login(user or self.user)

    def kart_token(self, numara="4242424242424242", client=None):
        r = self.post("/api/odeme/sandbox/kart-token/", {"kart_no": numara, "ay": 12, "yil": timezone.now().year + 2, "cvv": "123"}, client)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()["kart_token"]

    def rezerve(self, koltuk_idx=(0,), client=None):
        r = self.post(
            "/api/rezervasyon/", {"seans_id": self.seans.id, "koltuklar": [self.koltuklar[i].id for i in koltuk_idx]}, client
        )
        return r

    def satin_al(self, koltuk_idx=(0,), client=None, kart_kaydet=False):
        r = self.rezerve(koltuk_idx, client)
        self.assertEqual(r.status_code, 201, r.content)
        siparis_no = r.json()["siparis"]["siparis_no"]
        r = self.post(
            "/api/odeme/",
            {"siparis_no": siparis_no, "kart_token": self.kart_token(client=client), "kart_kaydet": kart_kaydet,
             "on_bilgilendirme_onay": True, "mesafeli_satis_onay": True},
            client,
        )
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()
