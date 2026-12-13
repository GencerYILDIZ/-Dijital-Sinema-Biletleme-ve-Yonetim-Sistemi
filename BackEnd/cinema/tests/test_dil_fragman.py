"""Dublaj/altyazı bilgisi ve YouTube fragman bağlantısı testleri."""
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.utils import timezone

from cinema.models import Film, Seans, youtube_adresi, youtube_video_id
from core.tests.yardimci import ApiTestCase


class YoutubeBaglantiTestleri(ApiTestCase):
    def test_desteklenen_bicimler(self):
        vid = "dQw4w9WgXcQ"
        for adres in [
            f"https://www.youtube.com/watch?v={vid}",
            f"https://youtube.com/watch?v={vid}&t=42s",
            f"https://m.youtube.com/watch?v={vid}",
            f"https://youtu.be/{vid}?si=abc",
            f"youtu.be/{vid}",
            f"https://www.youtube.com/shorts/{vid}",
            f"https://www.youtube.com/embed/{vid}",
        ]:
            self.assertEqual(youtube_video_id(adres), vid, adres)
            self.assertEqual(youtube_adresi(adres), f"https://www.youtube.com/watch?v={vid}")

    def test_youtube_olmayan_reddedilir(self):
        for adres in ["https://vimeo.com/12345", "https://www.youtube.com/channel/abc",
                      "https://youtube.com.kotu-site.com/watch?v=dQw4w9WgXcQ", "javascript:alert(1)",
                      "https://www.youtube.com/watch?v=kisa", ""]:
            self.assertIsNone(youtube_video_id(adres), adres)


class AdminFragmanTestleri(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user.is_staff = True
        self.user.save()
        self.giris()

    def _form(self, **ek):
        veri = {"ad": "Fragmanlı Film", "sure_dk": "120", "puan": "7", "yas_siniri": "13", "vizyon_durumu": "vizyon",
                "turler": "Aksiyon", "etiketler": "heyecan,arkadas"}
        veri.update(ek)
        return veri

    def test_youtube_baglantisi_kaydedilir_ve_standartlasir(self):
        r = self.client.post("/api/admin/filmler/", self._form(fragman_url="https://youtu.be/dQw4w9WgXcQ?si=x"))
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["film"]["fragman_url"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        # sitedeki film listesinde de görünür (kartta Fragman butonu için)
        liste = self.client.get("/api/filmler/").json()["filmler"]
        self.assertIn("https://www.youtube.com/watch?v=dQw4w9WgXcQ", [f["fragman_url"] for f in liste])

    def test_youtube_olmayan_adres_hata_verir(self):
        r = self.client.post("/api/admin/filmler/", self._form(fragman_url="https://vimeo.com/123"))
        self.assertEqual(r.status_code, 400)
        self.assertIn("fragman_url", r.json()["alanlar"])

    def test_fragman_silinebilir(self):
        self.film.fragman_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        self.film.save()
        r = self.client.post(f"/api/admin/filmler/{self.film.id}/", self._form(ad=self.film.ad, fragman_url=""))
        self.assertEqual(r.status_code, 200, r.content)
        self.film.refresh_from_db()
        self.assertEqual(self.film.fragman_url, "")


class DilTestleri(ApiTestCase):
    def test_varsayilan_dublaj_ve_film_listesinde_diller(self):
        self.assertEqual(self.seans.dil, Seans.DUBLAJ)
        f = next(x for x in self.client.get("/api/filmler/").json()["filmler"] if x["id"] == self.film.id)
        self.assertEqual(f["diller"], ["dublaj"])
        self.assertTrue(f["dublaj_var"])
        self.assertFalse(f["altyazi_var"])

    def test_sadece_altyazili_film_dublaj_yok_bilgisi(self):
        self.seans.dil = Seans.ALTYAZI
        self.seans.save()
        r = self.client.get(f"/api/filmler/{self.film.id}/seanslar/").json()
        self.assertFalse(r["film"]["dublaj_var"])
        self.assertTrue(r["film"]["altyazi_var"])
        seans = [s for g in r["gunler"] for s in g["seanslar"]][0]
        self.assertEqual(seans["dil"], "altyazi")
        self.assertEqual(seans["dil_metin"], "Altyazılı")

    def test_gecmis_seansin_dili_sayilmaz(self):
        Seans.objects.create(film=self.film, salon=self.salon, baslangic=timezone.now() - timedelta(hours=3),
                             fiyat=Decimal("100"), dil=Seans.ALTYAZI)
        f = self.client.get(f"/api/filmler/{self.film.id}/").json()["film"]
        self.assertEqual(f["diller"], ["dublaj"])

    def test_bilet_ve_e_postada_dil_yazar(self):
        self.seans.dil = Seans.ALTYAZI
        self.seans.save()
        self.giris()
        self.satin_al((0,))
        bilet = self.client.get("/api/biletler/").json()["aktif"][0]
        self.assertEqual(bilet["dil_metin"], "Altyazılı")
        onay = [m for m in mail.outbox if "bilet" in m.subject.lower() or "Bilet" in m.body]
        self.assertTrue(any("Dil: Altyazılı" in m.body for m in onay))


class AdminSeansDilTestleri(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user.is_staff = True
        self.user.save()
        self.film.altyazi = True          # film iki dili de destekliyor
        self.film.save()
        self.giris()

    def _ekle(self, **ek):
        yarin = (timezone.localdate() + timedelta(days=2)).isoformat()
        veri = {"film_id": self.film.id, "salon_id": self.salon.id, "tarih": yarin, "saatler": "10:00, 14:00", "fiyat": 150}
        veri.update(ek)
        return self.post("/api/admin/seanslar/", veri)

    def test_dil_secilerek_seans_eklenir(self):
        r = self._ekle(dil="altyazi")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual({s["dil"] for s in r.json()["olusan"]}, {"altyazi"})

    def test_gecersiz_dil_reddedilir(self):
        r = self._ekle(dil="ingilizce")
        self.assertEqual(r.status_code, 400)
        self.assertIn("dil", r.json()["alanlar"])

    def test_dil_degistirilir_ama_satis_varsa_engellenir(self):
        r = self.post(f"/api/admin/seanslar/{self.seans.id}/", {"dil": "altyazi"}, method="patch")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["seans"]["dil"], "altyazi")
        self.satin_al((0,))
        r = self.post(f"/api/admin/seanslar/{self.seans.id}/", {"dil": "dublaj"}, method="patch")
        self.assertEqual(r.status_code, 409)
        self.seans.refresh_from_db()
        self.assertEqual(self.seans.dil, "altyazi")


class FilmDilDestegiTestleri(ApiTestCase):
    """Yönetici filmin dillerini onay kutusuyla seçer; seans sadece desteklenen dilde açılır."""

    def setUp(self):
        super().setUp()
        self.user.is_staff = True
        self.user.save()
        self.giris()
        self.film_url = f"/api/admin/filmler/{self.film.id}/"

    def _film_kaydet(self, **diller):
        veri = {"ad": self.film.ad, "sure_dk": self.film.sure_dk, "puan": "7.5", "yas_siniri": 13, "vizyon_durumu": "vizyon"}
        veri.update(diller)
        return self.client.post(self.film_url, veri)        # form (multipart) olarak gider

    def test_desteklenmeyen_dilde_seans_acilmaz(self):
        yarin = (timezone.localdate() + timedelta(days=2)).isoformat()
        veri = {"film_id": self.film.id, "salon_id": self.salon.id, "tarih": yarin, "saatler": "10:00", "fiyat": 150, "dil": "altyazi"}
        r = self.post("/api/admin/seanslar/", veri)
        self.assertEqual(r.status_code, 400)
        self.assertIn("desteklemiyor", r.json()["alanlar"]["dil"])
        r = self._film_kaydet(dublaj="1", altyazi="1")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["film"]["altyazi"])
        self.assertEqual(self.post("/api/admin/seanslar/", veri).status_code, 201)
        # Müşteri tarafında da görünür
        f = next(x for x in self.client.get("/api/filmler/").json()["filmler"] if x["id"] == self.film.id)
        self.assertTrue(f["dublaj"] and f["altyazi"])

    def test_en_az_bir_dil_ve_seansi_olan_dil_kapatilamaz(self):
        r = self._film_kaydet(dublaj="0", altyazi="0")
        self.assertEqual(r.status_code, 400)
        self.assertIn("dublaj", r.json()["alanlar"])
        # Filmin ileri tarihli dublaj seansı var (ApiTestCase'teki seans) → dublaj kapatılamaz
        r = self._film_kaydet(dublaj="0", altyazi="1")
        self.assertEqual(r.status_code, 400)
        self.assertIn("ileri tarihli", r.json()["alanlar"]["dublaj"])


class IngilizceSiteTestleri(ApiTestCase):
    """dc_dil=en çerezi: film konusu İngilizce alandan, tür adları İngilizce gelir; yönetim formu Türkçe kalır."""

    def setUp(self):
        super().setUp()
        self.film.konu = "Türkçe konu"
        self.film.konu_en = "English plot"
        self.film.save()

    def test_konu_ve_turler_dile_gore(self):
        r = self.client.get(f"/api/filmler/{self.film.id}/").json()["film"]
        self.assertEqual((r["konu"], r["turler"]), ("Türkçe konu", ["Komedi"]))
        self.client.cookies["dc_dil"] = "en"
        r = self.client.get(f"/api/filmler/{self.film.id}/").json()["film"]
        self.assertEqual((r["konu"], r["turler"]), ("English plot", ["Comedy"]))
        # İngilizce konu boşsa Türkçesi gösterilir
        self.film.konu_en = ""
        self.film.save()
        self.assertEqual(self.client.get(f"/api/filmler/{self.film.id}/").json()["film"]["konu"], "Türkçe konu")

    def test_yonetim_formu_her_zaman_turkce(self):
        self.user.is_staff = True
        self.user.save()
        self.giris()
        self.client.cookies["dc_dil"] = "en"
        f = self.client.get(f"/api/admin/filmler/{self.film.id}/").json()["film"]
        self.assertEqual((f["konu"], f["konu_en"], f["turler"]), ("Türkçe konu", "English plot", ["Komedi"]))
        veri = {"ad": self.film.ad, "sure_dk": 100, "puan": "7.5", "yas_siniri": 13, "vizyon_durumu": "vizyon",
                "konu": "Yeni konu", "konu_en": "New plot"}
        self.assertEqual(self.client.post(f"/api/admin/filmler/{self.film.id}/", veri).status_code, 200)
        self.film.refresh_from_db()
        self.assertEqual((self.film.konu, self.film.konu_en), ("Yeni konu", "New plot"))
