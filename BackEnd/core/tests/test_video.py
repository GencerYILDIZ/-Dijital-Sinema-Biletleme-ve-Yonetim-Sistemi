import os

from django.conf import settings
from django.test import SimpleTestCase


class VideoTestleri(SimpleTestCase):
    def setUp(self):
        self.yol = os.path.join(settings.FRONTEND_DIR, "video", "arkaplan-mobil.mp4")
        self.boyut = os.path.getsize(self.yol)

    def test_tam_dosya(self):
        r = self.client.get("/video/arkaplan-mobil.mp4")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Accept-Ranges"], "bytes")
        self.assertEqual(int(r["Content-Length"]), self.boyut)
        self.assertEqual(r["Content-Type"], "video/mp4")

    def test_parca(self):
        r = self.client.get("/video/arkaplan-mobil.mp4", HTTP_RANGE="bytes=0-1")
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r["Content-Range"], f"bytes 0-1/{self.boyut}")
        self.assertEqual(len(r.content), 2)
        with open(self.yol, "rb") as f:
            self.assertEqual(r.content, f.read(2))
        r = self.client.get("/video/arkaplan-mobil.mp4", HTTP_RANGE="bytes=100-")
        self.assertEqual(r.status_code, 206)
        self.assertTrue(r["Content-Range"].startswith("bytes 100-"))
        r = self.client.get("/video/arkaplan-mobil.mp4", HTTP_RANGE=f"bytes={self.boyut + 5}-")
        self.assertEqual(r.status_code, 416)

    def test_gecersiz_ad_ve_dizin_disi(self):
        self.assertEqual(self.client.get("/video/yok.mp4").status_code, 404)
        self.assertEqual(self.client.get("/video/..%2Fsettings.py").status_code, 404)
        self.assertEqual(self.client.get("/video/arkaplan.exe").status_code, 404)
