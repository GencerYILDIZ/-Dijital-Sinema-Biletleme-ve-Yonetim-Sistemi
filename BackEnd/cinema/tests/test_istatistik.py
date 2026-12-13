from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from cinema.models import Seans
from core.tests.yardimci import ApiTestCase


class SeansListesiVeIstatistikTestleri(ApiTestCase):
    """Admin › Seanslar, Geçmiş Seanslar ve İstatistik sekmeleri."""

    def setUp(self):
        super().setUp()
        self.user2.is_staff = True
        self.user2.save()

    def _gecmise_al(self, seans, gun=1):
        Seans.objects.filter(pk=seans.pk).update(baslangic=timezone.now() - timedelta(days=gun))

    def test_gelecek_seanslar_ve_duzenleme(self):
        self.giris(self.user2)
        r = self.client.get("/api/admin/seanslar/")
        self.assertEqual(r.status_code, 200, r.content)
        s = r.json()["seanslar"]
        self.assertEqual([x["id"] for x in s], [self.seans.id])
        self.assertEqual((s[0]["film"], s[0]["kapasite"], s[0]["satilan"]), ("Test Filmi", 12, 0))
        # Sekmeden düzenleme: saat ve fiyat değişir
        yarin = (timezone.localdate() + timedelta(days=3)).isoformat()
        r = self.post(f"/api/admin/seanslar/{self.seans.id}/", {"tarih": yarin, "saat": "21:15", "fiyat": 175}, method="patch")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["seans"]["saat"], "21:15")
        # Film filtresi
        self.assertEqual(self.client.get("/api/admin/seanslar/?film=999").json()["seanslar"], [])

    def test_gecmis_seans_kayitlari_ve_istatistik(self):
        self.giris(self.user)
        self.satin_al((0, 1, 2))                                     # 3 bilet / 12 koltuk
        self._gecmise_al(self.seans)
        self.giris(self.user2)
        self.assertEqual(self.client.get("/api/admin/seanslar/").json()["seanslar"], [])   # artık gelecekte değil
        r = self.client.get("/api/admin/seanslar/?gecmis=1").json()
        self.assertEqual(len(r["seanslar"]), 1)
        x = r["seanslar"][0]
        self.assertEqual((x["satilan"], x["kapasite"], x["doluluk"]), (3, 12, 25.0))
        self.assertEqual(r["ozet"]["bilet"], 3)
        self.assertEqual(r["ozet"]["hasilat"], 600.0)

        st = self.client.get("/api/admin/istatistik/?gun=30").json()
        self.assertEqual(st["ozet"]["bilet"], 3)
        self.assertEqual(st["ozet"]["doluluk"], 25.0)
        self.assertEqual(len(st["saatler"]), 1)
        self.assertEqual(st["filmler"][0]["ad"], "Test Filmi")
        saat = st["saatler"][0]["saat"]
        self.assertEqual(st["filmler"][0]["saatler"][saat]["bilet"], 3)
        self.assertEqual(st["ozet"]["en_dolu_seans"]["bilet"], 3)
        # Isı haritası 7 gün satırı içerir
        self.assertEqual(len(st["isi_haritasi"]["satirlar"]), 7)

    def test_bos_ve_kapatilmis_seans_istatistige_girmez(self):
        kapali = Seans.objects.create(film=self.film, salon=self.salon, baslangic=timezone.now() - timedelta(days=2),
                                      fiyat=Decimal("100"), aktif=False)
        self.giris(self.user2)
        st = self.client.get("/api/admin/istatistik/?gun=30").json()
        self.assertEqual(st["ozet"]["seans"], 0)
        self.assertTrue(kapali.pk)

    def test_yetkisiz_erisemez(self):
        self.giris(self.user)
        self.assertEqual(self.client.get("/api/admin/istatistik/").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/seanslar/?gecmis=1").status_code, 403)
