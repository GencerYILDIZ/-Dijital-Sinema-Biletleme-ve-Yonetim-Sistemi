"""
Arşivdeki (canlı akıştan kaldırılmış) giriş kayıtlarını temizler.

  python manage.py giris_temizle          → Admin › Bilet Doğrulama'daki "24 saat sonra kendiliğinden sil" ayarı açıksa,
                                            kaldırılalı 24 saati geçen kayıtları siler
  python manage.py giris_temizle --hepsi  → ayardan bağımsız, arşivdeki bütün kayıtları siler

Not: Ayar açıkken bu temizlik Bilet Doğrulama sayfası her açıldığında zaten kendiliğinden yapılır;
bu komut sadece Windows Görev Zamanlayıcı ile her gün çalıştırmak isteyenler içindir.
"""
from django.core.management.base import BaseCommand

from orders.giris_views import otomatik_temizle
from orders.models import GirisKaydi


class Command(BaseCommand):
    help = "Canlı akıştan kaldırılmış giriş kayıtlarını kalıcı siler."

    def add_arguments(self, parser):
        parser.add_argument("--hepsi", action="store_true", help="Arşivdeki bütün kayıtları sil")

    def handle(self, *args, **opts):
        if opts["hepsi"]:
            n, _ = GirisKaydi.objects.filter(kaldirildi=True).delete()
        else:
            n = otomatik_temizle()
        self.stdout.write(self.style.SUCCESS(f"{n} giriş kaydı kalıcı olarak silindi."))
