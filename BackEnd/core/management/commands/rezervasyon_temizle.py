"""
Süresi dolan rezervasyonları boşa düşürür. Sistem bunu zaten her rezervasyon
isteğinde ilgili seans için yapar; bu komut zamanlanmış görev (cron / Windows
Görev Zamanlayıcı) ile dakikada bir çalıştırılarak tabloyu temiz tutar.

    python manage.py rezervasyon_temizle
"""
from django.core.management.base import BaseCommand

from orders.services import suresi_dolanlari_temizle


class Command(BaseCommand):
    help = "Süresi dolan koltuk rezervasyonlarını serbest bırakır."

    def handle(self, *args, **options):
        biletler, siparisler = suresi_dolanlari_temizle()
        self.stdout.write(self.style.SUCCESS(f"{biletler} koltuk, {siparisler} sipariş serbest bırakıldı."))
