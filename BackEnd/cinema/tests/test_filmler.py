from datetime import timedelta


from cinema.models import Film, Seans
from core.tests.yardimci import ApiTestCase


class SinemaTestleri(ApiTestCase):
    def test_film_listesi_ve_arama(self):
        Film.objects.create(ad="Yakında Gelecek", sure_dk=90, vizyon_durumu=Film.YAKINDA)
        r = self.client.get("/api/filmler/?kategori=vizyon").json()
        self.assertEqual([f["ad"] for f in r["filmler"]], ["Test Filmi"])
        self.assertTrue(r["filmler"][0]["seans_var"])
        r = self.client.get("/api/filmler/?q=komedi").json()  # türe göre arama
        self.assertEqual(r["adet"], 1)
        r = self.client.get("/api/filmler/?q=' OR 1=1 --").json()  # SQLi denemesi sadece boş sonuç verir
        self.assertEqual(r["adet"], 0)

    def test_seanslar_6_gun_gruplu(self):
        r = self.client.get(f"/api/filmler/{self.film.id}/seanslar/").json()
        self.assertEqual(len(r["gunler"]), 6)
        self.assertEqual(r["gunler"][1]["gun"], "Yarın")
        self.assertEqual(sum(len(g["seanslar"]) for g in r["gunler"]), 1)

    def test_koltuk_haritasi(self):
        r = self.client.get(f"/api/seanslar/{self.seans.id}/koltuklar/").json()
        self.assertEqual(len(r["siralar"]), 3)
        self.assertEqual(r["bos_koltuk"], 12)
        self.giris()
        self.rezerve((0, 1))
        r = self.client.get(f"/api/seanslar/{self.seans.id}/koltuklar/").json()
        durumlar = [k["durum"] for k in r["siralar"][0]["koltuklar"]]
        self.assertEqual(durumlar[:3], ["secili", "secili", "bos"])
        self.assertIsNotNone(r["bekleyen_siparis"])
        self.giris(self.user2)
        r = self.client.get(f"/api/seanslar/{self.seans.id}/koltuklar/").json()
        self.assertEqual(r["siralar"][0]["koltuklar"][0]["durum"], "dolu")

    def test_oneri_motoru(self):
        r = self.client.get("/api/oneri/").json()
        self.assertEqual(len(r["sorular"]), 4)
        r = self.post("/api/oneri/", {"mod": "gulmek", "kitle": "arkadas", "sure": "kisa", "zaman": "hafta"}).json()
        self.assertEqual(r["oneriler"][0]["film"]["ad"], "Test Filmi")
        self.assertEqual(r["oneriler"][0]["puan"], 6)
        self.assertIn("Neden önerdik?", r["oneriler"][0]["neden"])
        # çocukla: 13+ film elenir
        r = self.post("/api/oneri/", {"mod": "gulmek", "kitle": "aile", "zaman": "hafta"}).json()
        self.assertEqual(r["oneriler"], [])
        # seansı olmayan film önerilmez
        Seans.objects.all().delete()
        r = self.post("/api/oneri/", {"mod": "gulmek", "kitle": "arkadas"}).json()
        self.assertEqual(r["oneriler"], [])
        self.assertEqual(self.post("/api/oneri/", {"mod": "x"}).status_code, 400)

    def test_seans_cakisma_dogrulamasi(self):
        from django.core.exceptions import ValidationError
        s = Seans(film=self.film, salon=self.salon, baslangic=self.seans.baslangic + timedelta(minutes=60), fiyat=100)
        with self.assertRaises(ValidationError):
            s.full_clean()
        s.baslangic = self.seans.baslangic + timedelta(minutes=120)
        s.full_clean()
