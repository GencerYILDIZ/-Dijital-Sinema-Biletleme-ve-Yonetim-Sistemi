import io
import json
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from cinema.models import Film, Seans
from core.tests.yardimci import ApiTestCase
from orders.models import Bilet

# 1x1 PNG
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


class YonetimTestleri(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user.is_staff = True
        self.user.save()
        self.giris()

    def _film_form(self, **ek):
        veri = {"ad": "Yeni Film", "sure_dk": "120", "puan": "7,5", "yas_siniri": "13", "vizyon_durumu": "vizyon",
                "turler": "Aksiyon, komedi", "etiketler": "heyecan,arkadas", "konu": "Konu", "yonetmen": "Y"}
        veri.update(ek)
        return veri

    def test_yetkisiz_erisemez(self):
        self.giris(self.user2)
        self.assertEqual(self.client.get("/api/admin/filmler/").status_code, 403)
        self.assertEqual(self.client.post("/api/admin/filmler/", self._film_form()).status_code, 403)

    def test_film_ekle_afisli_guncelle_sil(self):
        r = self.client.post("/api/admin/filmler/", {**self._film_form(), "afis": SimpleUploadedFile("a.png", PNG, "image/png")})
        self.assertEqual(r.status_code, 201, r.content)
        f = r.json()["film"]
        self.assertTrue(f["afis"].endswith(".png"))
        self.assertEqual(sorted(f["turler"]), ["Aksiyon", "Komedi"])   # mevcut "Komedi" türü tekrar oluşmadı
        self.assertEqual(sorted(f["etiketler"]), ["arkadas", "heyecan"])
        self.assertEqual(f["puan"], 7.5)
        # güncelle
        r = self.client.post(f"/api/admin/filmler/{f['id']}/", self._film_form(ad="Yeni Film 2", vizyon_durumu="yakinda", afis_sil="1"))
        self.assertEqual(r.json()["film"]["ad"], "Yeni Film 2")
        self.assertEqual(r.json()["film"]["afis"], "")
        # sil (satış yok → tamamen silinir)
        r = self.client.delete(f"/api/admin/filmler/{f['id']}/")
        self.assertFalse(r.json()["arsivlendi"])
        self.assertFalse(Film.objects.filter(pk=f["id"]).exists())

    def test_gecersiz_film_ve_sahte_resim(self):
        r = self.client.post("/api/admin/filmler/", {**self._film_form(ad="", sure_dk="0", puan="11"),
                                                     "afis": SimpleUploadedFile("a.png", b"bu bir resim degil", "image/png")})
        self.assertEqual(set(r.json()["alanlar"]), {"ad", "sure_dk", "puan", "afis"})

    def test_satisi_olan_film_arsivlenir(self):
        self.satin_al((0,))
        r = self.client.delete(f"/api/admin/filmler/{self.film.id}/")
        self.assertTrue(r.json()["arsivlendi"])
        self.film.refresh_from_db()
        self.assertEqual(self.film.vizyon_durumu, Film.ARSIV)
        self.assertFalse(Seans.objects.filter(film=self.film, aktif=True).exists())

    def test_toplu_seans_ekle_cakisma_atlanir(self):
        yarin = (timezone.localdate() + timedelta(days=2)).isoformat()
        govde = {"film_id": self.film.id, "salon_id": self.salon.id, "tarih": yarin, "gun_sayisi": 3,
                 "saatler": "11:00, 14:00", "fiyat": "175"}
        r = self.post("/api/admin/seanslar/", govde)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(r.json()["olusan"]), 6)
        r = self.post("/api/admin/seanslar/", {**govde, "saatler": "12:00"})   # 11:00 seansıyla çakışır
        self.assertEqual(len(r.json()["olusan"]), 0)
        self.assertEqual(len(r.json()["atlanan"]), 3)
        r = self.client.get(f"/api/admin/filmler/{self.film.id}/seanslar/").json()
        self.assertEqual(len(r["seanslar"]), 7)  # 6 yeni + setUp'taki 1

    def test_seans_guncelle_ve_sil(self):
        r = self.post(f"/api/admin/seanslar/{self.seans.id}/", {"fiyat": "250", "saat": "23:15"}, method="patch")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["seans"]["fiyat"], 250.0)
        self.assertEqual(r.json()["seans"]["saat"], "23:15")
        self.satin_al((0,))
        r = self.post(f"/api/admin/seanslar/{self.seans.id}/", {"saat": "10:00"}, method="patch")
        self.assertEqual(r.json()["kod"], "satis_var")
        r = self.client.delete(f"/api/admin/seanslar/{self.seans.id}/")
        self.assertTrue(r.json()["kapatildi"])
        self.assertTrue(Bilet.objects.filter(seans=self.seans).exists())

    def test_meta(self):
        r = self.client.get("/api/admin/meta/").json()
        self.assertEqual(r["salonlar"][0]["kapasite"], 12)
        self.assertEqual(len(r["etiketler"]["mod"]), 5)

    # --- toplu seans silme ---
    def _seans_ac(self, gun=3, saatler="11:00, 14:00, 17:00, 20:00"):
        tarih = (timezone.localdate() + timedelta(days=2)).isoformat()
        r = self.post("/api/admin/seanslar/", {"film_id": self.film.id, "salon_id": self.salon.id, "tarih": tarih,
                                                "gun_sayisi": gun, "saatler": saatler, "fiyat": "150"})
        self.assertEqual(r.status_code, 201, r.content)
        return [s["id"] for s in r.json()["olusan"]]

    def test_toplu_sil_secilenler_satilana_dokunmaz(self):
        idler = self._seans_ac(gun=2)                       # 8 seans
        self.satin_al((0,))                                 # setUp'taki seansta satış var
        r = self.post("/api/admin/seanslar/toplu-sil/", {"film_id": self.film.id, "idler": idler + [self.seans.id]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["silinen"], r.json()["atlanan"]), (8, 1))
        self.assertFalse(Seans.objects.filter(pk__in=idler).exists())
        self.seans.refresh_from_db()
        self.assertTrue(self.seans.aktif)                   # satılmış seans aynen duruyor

    def test_toplu_sil_sayiyla_en_ileri_tarihlileri_siler(self):
        idler = self._seans_ac(gun=3)                       # 12 seans, en yakını setUp'taki seans
        r = self.post("/api/admin/seanslar/toplu-sil/", {"film_id": self.film.id, "adet": 5})
        self.assertEqual(r.json()["silinen"], 5, r.content)
        kalan = list(Seans.objects.filter(film=self.film).order_by("baslangic"))
        self.assertEqual(len(kalan), 8)                     # 12 + 1 - 5
        silinen = set(idler) - {s.id for s in kalan}
        self.assertEqual(sorted(silinen), sorted(idler)[-5:])   # en son eklenen (en ileri tarihli) 5 seans
        # Bilet kaydı olan seans sayıyla silmede seçilmez
        self.satin_al((0,))
        r = self.post("/api/admin/seanslar/toplu-sil/", {"film_id": self.film.id, "adet": 100})
        self.assertEqual(r.json()["silinen"], 7)
        self.assertTrue(Seans.objects.filter(pk=self.seans.pk).exists())

    def test_toplu_sil_eski_rezervasyonlu_seans_kapatilir(self):
        r = self.rezerve((0,))
        self.assertEqual(r.status_code, 201, r.content)
        Bilet.objects.filter(seans=self.seans).update(rezervasyon_bitis=timezone.now() - timedelta(minutes=1))
        r = self.post("/api/admin/seanslar/toplu-sil/", {"film_id": self.film.id, "idler": [self.seans.id]})
        self.assertEqual(r.json()["kapatilan"], 1, r.content)
        self.seans.refresh_from_db()
        self.assertFalse(self.seans.aktif)

    def test_toplu_sil_gecersiz_ve_yetkisiz(self):
        self.assertEqual(self.post("/api/admin/seanslar/toplu-sil/", {"film_id": self.film.id, "adet": 0}).status_code, 400)
        self.assertEqual(self.post("/api/admin/seanslar/toplu-sil/", {"film_id": self.film.id, "idler": []}).status_code, 400)
        self.assertEqual(self.post("/api/admin/seanslar/toplu-sil/", {"film_id": 999999, "adet": 1}).status_code, 404)
        self.giris(self.user2)
        r = self.post("/api/admin/seanslar/toplu-sil/", {"film_id": self.film.id, "adet": 1})
        self.assertEqual(r.status_code, 403)
        self.assertTrue(Seans.objects.filter(pk=self.seans.pk).exists())

    def test_kapali_dil_onayla_acilip_seans_eklenir(self):
        self.film.dublaj, self.film.altyazi = True, False
        self.film.save()
        tarih = (timezone.localdate() + timedelta(days=2)).isoformat()
        veri = {"film_id": self.film.id, "salon_id": self.salon.id, "tarih": tarih, "saatler": "12:00", "fiyat": "150", "dil": "altyazi"}
        r = self.post("/api/admin/seanslar/", veri)                     # onaysız: uyarı
        self.assertIn("dil", r.json()["alanlar"])
        self.film.refresh_from_db()
        self.assertFalse(self.film.altyazi)
        r = self.post("/api/admin/seanslar/", {**veri, "saatler": "", "dil_ac": True})   # başka hata varsa dil açılmaz
        self.assertEqual(r.status_code, 400)
        self.film.refresh_from_db()
        self.assertFalse(self.film.altyazi)
        r = self.post("/api/admin/seanslar/", {**veri, "dil_ac": True})  # onaylı: dil açılır, seans eklenir
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["olusan"][0]["dil"], "altyazi")
        self.film.refresh_from_db()
        self.assertTrue(self.film.altyazi and self.film.dublaj)
