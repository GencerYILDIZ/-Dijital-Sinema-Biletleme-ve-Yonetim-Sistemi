from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from cinema.models import Koltuk, Salon, Seans
from core.tests.yardimci import ApiTestCase


class SalonYonetimTestleri(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user2.is_staff = True
        self.user2.save()

    def test_salon_ekle_ve_harita(self):
        self.giris(self.user2)
        r = self.post("/api/admin/salonlar/", {"ad": "Salon 9", "sira_sayisi": 4, "sira_basi_koltuk": 6})
        self.assertEqual(r.status_code, 201, r.content)
        sid = r.json()["salon"]["id"]
        self.assertEqual(r.json()["salon"]["kapasite"], 24)
        h = self.client.get(f"/api/admin/salonlar/{sid}/").json()
        self.assertEqual([s["sira"] for s in h["siralar"]], ["A", "B", "C", "D"])
        self.assertEqual(self.post("/api/admin/salonlar/", {"ad": "salon 9", "sira_sayisi": 2, "sira_basi_koltuk": 2}).status_code, 400)
        self.assertEqual(self.post("/api/admin/salonlar/", {"ad": "X", "sira_sayisi": 30, "sira_basi_koltuk": 2}).status_code, 400)

    def test_buyut_kucult_ve_koltuk_kapat(self):
        self.giris(self.user)
        self.satin_al((0,))                                  # A1'in ileri tarihli bileti var
        self.giris(self.user2)
        url = f"/api/admin/salonlar/{self.salon.id}/"
        r = self.post(url, {"sira_sayisi": 4, "sira_basi_koltuk": 5}, method="patch")   # 3x4 → 4x5
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.salon.koltuklar.count(), 20)
        r = self.post(url, {"sira_sayisi": 2, "sira_basi_koltuk": 3}, method="patch")   # küçült (A1 içeride kalır)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.salon.koltuklar.count(), 6)
        # Bileti olan koltuk kapatılamaz, diğerleri kapanır
        a1, a2 = self.koltuklar[0].id, self.koltuklar[1].id
        r = self.post(f"{url}koltuklar/", {"koltuklar": [a1, a2], "aktif": False}).json()
        self.assertEqual(r["atlanan"], ["A1"])
        self.assertFalse(Koltuk.objects.get(pk=a2).aktif)
        self.assertTrue(Koltuk.objects.get(pk=a1).aktif)
        # Geçersiz boyut reddedilir
        self.assertEqual(self.post(url, {"sira_basi_koltuk": 0}, method="patch").status_code, 400)

    def test_bileti_olan_koltugu_disarida_birakamaz(self):
        self.giris(self.user)
        self.satin_al((11,))                                 # C4 (son koltuk)
        self.giris(self.user2)
        r = self.post(f"/api/admin/salonlar/{self.salon.id}/", {"sira_sayisi": 2}, method="patch")
        self.assertEqual(r.status_code, 409, r.content)
        self.assertIn("C4", r.json()["hata"])

    def test_pasif_ve_silme_kurallari(self):
        self.giris(self.user2)
        url = f"/api/admin/salonlar/{self.salon.id}/"
        self.assertEqual(self.post(url, {"aktif": False}, method="patch").status_code, 409)   # ileri tarihli seans var
        self.assertEqual(self.client.delete(url).status_code, 409)
        Seans.objects.filter(salon=self.salon).update(baslangic=timezone.now() - timedelta(days=1))
        r = self.client.delete(url).json()
        self.assertTrue(r["pasif"])                                                           # geçmiş seans var → pasif
        bos = Salon.objects.create(ad="Boş", sira_sayisi=1, sira_basi_koltuk=1)
        self.assertFalse(self.client.delete(f"/api/admin/salonlar/{bos.id}/").json()["pasif"])

    def test_harita_kucultulmus_salonda_disaridakileri_gostermez(self):
        self.giris(self.user)
        # Geçmiş bir seansta C4 satılmış gibi: bileti olan koltuk küçültmede pasif kalır
        eski = Seans.objects.create(film=self.film, salon=self.salon, baslangic=timezone.now() + timedelta(hours=5), fiyat=Decimal("100"))
        self.seans = eski
        self.satin_al((11,))
        Seans.objects.filter(pk=eski.pk).update(baslangic=timezone.now() - timedelta(days=2))
        self.giris(self.user2)
        r = self.post(f"/api/admin/salonlar/{self.salon.id}/", {"sira_sayisi": 2}, method="patch")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(Koltuk.objects.filter(salon=self.salon, sira="C", numara=4, aktif=False).exists())
        harita = self.client.get(f"/api/seanslar/{Seans.objects.filter(baslangic__gt=timezone.now()).first().id}/koltuklar/").json()
        self.assertEqual([s["sira"] for s in harita["siralar"]], ["A", "B"])


class KoltukSilEkleTestleri(ApiTestCase):
    """Yönetici koltuğu tamamen silebilir ve boş kalan yere tekrar koltuk ekleyebilir."""

    def setUp(self):
        super().setUp()
        self.user2.is_staff = True
        self.user2.save()
        self.url = f"/api/admin/salonlar/{self.salon.id}/"

    def _yer(self, harita, kod):
        return next(k for r in harita["siralar"] for k in r["koltuklar"] if k["kod"] == kod)

    def test_sil_geri_gelmez_ve_bos_sira_kalkar(self):
        self.giris(self.user2)
        a2, b2 = self.koltuklar[1].id, self.koltuklar[5].id
        r = self.post(f"{self.url}koltuklar/", {"islem": "sil", "koltuklar": [a2, b2]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.salon.koltuklar.count(), 10)
        self.assertTrue(self._yer(r.json(), "A2")["yok"])                   # yeri boşluk olarak kalır, kaymaz
        # Salon adı değişince ya da salon büyüyünce silinen koltuklar geri gelmemeli
        self.post(self.url, {"ad": "Salon T2"}, method="patch")
        self.post(self.url, {"sira_sayisi": 4, "sira_basi_koltuk": 4}, method="patch")
        self.assertFalse(Koltuk.objects.filter(salon=self.salon, sira="A", numara=2).exists())
        self.assertEqual(self.salon.koltuklar.count(), 14)                   # D sırası eklendi (4 koltuk)
        # Son sıranın (D) bütün koltukları silinince sıra salondan kalkar
        d = list(self.salon.koltuklar.filter(sira="D").values_list("id", flat=True))
        r = self.post(f"{self.url}koltuklar/", {"islem": "sil", "koltuklar": d}).json()
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.sira_sayisi, 3)
        self.assertEqual([x["sira"] for x in r["siralar"]], ["A", "B", "C"])
        # Yeni sıra eklenince aynı harf (D) geri gelir
        r = self.post(f"{self.url}duzen/", {"islem": "sira_ekle", "adet": 1, "koltuk": 4}).json()
        self.assertEqual([x["sira"] for x in r["siralar"]], ["A", "B", "C", "D"])
        # Eski "boş yere koltuk ekle" artık yok; bütün koltuklar da silinemez
        self.assertEqual(self.post(f"{self.url}koltuklar/", {"islem": "ekle", "yerler": ["A2"]}).status_code, 400)
        hepsi = list(self.salon.koltuklar.values_list("id", flat=True))
        self.assertEqual(self.post(f"{self.url}koltuklar/", {"islem": "sil", "koltuklar": hepsi}).status_code, 400)

    def test_bileti_olan_koltuk_silinmez(self):
        self.giris(self.user)
        self.satin_al((0,))                                                     # A1, ileri tarihli seans
        self.giris(self.user2)
        a1 = self.koltuklar[0].id
        r = self.post(f"{self.url}koltuklar/", {"islem": "sil", "koltuklar": [a1]}).json()
        self.assertEqual(r["atlanan"], ["A1"])
        self.assertTrue(Koltuk.objects.get(pk=a1).aktif)
        # Seans geçmişte kaldıysa: eski bilet kaydı bozulmasın diye silinmez, kapatılır
        Seans.objects.filter(salon=self.salon).update(baslangic=timezone.now() - timedelta(days=1))
        r = self.post(f"{self.url}koltuklar/", {"islem": "sil", "koltuklar": [a1]}).json()
        self.assertIn("kapatıldı", r["mesaj"])
        self.assertFalse(Koltuk.objects.get(pk=a1).aktif)

    def test_musteri_haritasinda_koltuklar_kaymaz(self):
        self.giris(self.user2)
        self.post(f"{self.url}koltuklar/", {"islem": "sil", "koltuklar": [self.koltuklar[1].id]})   # A2
        harita = self.client.get(f"/api/seanslar/{self.seans.id}/koltuklar/").json()
        a = harita["siralar"][0]["koltuklar"]
        self.assertEqual([k["kod"] for k in a], ["A1", "A2", "A3", "A4"])
        self.assertEqual(a[1]["durum"], "yok")
        self.assertIsNone(a[1]["id"])
        self.assertEqual(harita["bos_koltuk"], 11)


class SiraKoltukDuzenTestleri(ApiTestCase):
    """Sayıyla sıra / koltuk ekleme ve kaldırma penceresi (salon 3 sıra × 4 koltuk)."""

    def setUp(self):
        super().setUp()
        self.user2.is_staff = True
        self.user2.save()
        self.giris(self.user2)
        self.url = f"/api/admin/salonlar/{self.salon.id}/duzen/"

    def _sira_uzunluklari(self):
        sonuc = {}
        for k in self.salon.koltuklar.filter(aktif=True):
            sonuc[k.sira] = sonuc.get(k.sira, 0) + 1
        return sonuc

    def test_sira_ekle(self):
        r = self.post(self.url, {"islem": "sira_ekle", "adet": 2, "koltuk": 6})
        self.assertEqual(r.status_code, 200, r.content)
        self.salon.refresh_from_db()
        self.assertEqual((self.salon.sira_sayisi, self.salon.sira_basi_koltuk), (5, 6))
        # Eski sıralar 4 koltukta kalır, salon genişlediği için onlara koltuk eklenmez
        self.assertEqual(self._sira_uzunluklari(), {"A": 4, "B": 4, "C": 4, "D": 6, "E": 6})
        self.assertEqual(self.post(self.url, {"islem": "sira_ekle", "adet": 30, "koltuk": 5}).status_code, 400)

    def test_koltuk_ekle_ve_kaldir(self):
        r = self.post(self.url, {"islem": "koltuk_ekle", "siralar": ["A", "C"], "adet": 3})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._sira_uzunluklari(), {"A": 7, "B": 4, "C": 7})
        r = self.post(self.url, {"islem": "koltuk_kaldir", "siralar": ["A", "C"], "adet": 3})
        self.assertEqual(r.status_code, 200, r.content)
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.sira_basi_koltuk, 4)            # sondaki boş sütunlar kırpıldı
        self.assertEqual(self._sira_uzunluklari(), {"A": 4, "B": 4, "C": 4})
        self.assertEqual(self.post(self.url, {"islem": "koltuk_ekle", "siralar": ["Z"], "adet": 1}).status_code, 400)

    def test_sira_kaldir_ve_bilet_kurali(self):
        self.giris(self.user)
        self.satin_al((8,))                                          # C1, ileri tarihli bilet
        self.giris(self.user2)
        r = self.post(self.url, {"islem": "sira_kaldir", "siralar": ["C"]})
        self.assertEqual(r.status_code, 409, r.content)
        self.assertIn("C1", r.json()["hata"])
        self.assertEqual(self.salon.koltuklar.filter(sira="C").count(), 4)   # hiçbirine dokunulmadı
        r = self.post(self.url, {"islem": "sira_kaldir", "siralar": ["B"]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(self.salon.koltuklar.filter(sira="B").exists())
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.sira_sayisi, 3)                  # ortadaki sıra boş kalır, C duruyor
        # Bütün koltuklar kaldırılamaz
        r = self.post(self.url, {"islem": "sira_kaldir", "siralar": ["A", "B", "C"]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("bütün koltukları", r.json()["hata"])


class EskiBosSiraTemizligiTestleri(ApiTestCase):
    """Eski sürümde sonda boş bırakılmış sıralar salon açılınca kalkar; yeni sıra doğru harften başlar."""

    def test_sonda_bos_sira_kirpilir(self):
        self.user2.is_staff = True
        self.user2.save()
        self.giris(self.user2)
        Salon.objects.filter(pk=self.salon.pk).update(sira_sayisi=5)       # D ve E sıraları boş (koltuksuz)
        r = self.client.get(f"/api/admin/salonlar/{self.salon.id}/").json()
        self.assertEqual(r["salon"]["sira_sayisi"], 3)
        self.assertEqual([x["sira"] for x in r["siralar"]], ["A", "B", "C"])
        r = self.post(f"/api/admin/salonlar/{self.salon.id}/duzen/", {"islem": "sira_ekle", "adet": 1, "koltuk": 4}).json()
        self.assertEqual(r["siralar"][-1]["sira"], "D")
