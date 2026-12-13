"""
Yardım botunun yerel yapay zekâ bağlantısını adım adım dener.

    python manage.py bot_test
"""
import time

from django.conf import settings
from django.core.management.base import BaseCommand

from support import bot
from support.models import SSS


class Command(BaseCommand):
    help = "Ollama / LM Studio bağlantısını ve Gemma cevabını test eder."

    def handle(self, *args, **options):
        ayar = settings.DUCKCINE
        saglayici, url, istenen = bot._ayar()
        self.stdout.write(f"Sağlayıcı : {saglayici}")
        self.stdout.write(f"Adres     : {url}")
        self.stdout.write(f"İstenen   : {istenen or '(otomatik)'}")
        self.stdout.write(f"Zaman aşımı: {ayar['OLLAMA_TIMEOUT']:.0f} sn\n")

        # 1) Sunucu açık mı, hangi modeller var?
        try:
            modeller = bot.modelleri_listele()
        except bot.BotHatasi as e:
            self.stdout.write(self.style.ERROR(f"1) Sunucu: ULAŞILAMADI\n   {e}"))
            if saglayici == "ollama":
                self.stdout.write("   Çözüm: Başlat menüsünden 'Ollama' uygulamasını açın (saatin yanında lama simgesi")
                self.stdout.write("   çıkmalı) veya ayrı bir PowerShell'de 'ollama serve' çalıştırıp açık bırakın.")
            else:
                self.stdout.write("   Çözüm: LM Studio > Developer (</>) sekmesi > modeli yükleyin > 'Start Server'.")
            return
        self.stdout.write(self.style.SUCCESS(f"1) Sunucu: AÇIK. Modeller: {', '.join(modeller) or '(yok)'}"))

        # 2) Hangi model kullanılacak?
        try:
            model = bot.model_sec()
        except bot.BotHatasi as e:
            self.stdout.write(self.style.ERROR(f"2) Model: {e}"))
            return
        self.stdout.write(self.style.SUCCESS(f"2) Kullanılacak model: {model}"))

        # 3) Gerçek bir soru sor
        sss = SSS.objects.filter(aktif=True).first()
        if not sss:
            self.stdout.write(self.style.WARNING("3) SSS tablosu boş. Önce: python manage.py seed_demo"))
            return
        self.stdout.write(f"3) Soru gönderiliyor: \"{sss.soru}\"  (ilk seferde model yüklenirken 30-60 sn sürebilir)")
        bas = time.time()
        try:
            cevap = bot.sohbet(bot.mesajlari_hazirla(sss))
        except bot.BotHatasi as e:
            self.stdout.write(self.style.ERROR(f"   HATA ({time.time() - bas:.1f} sn): {e}"))
            self.stdout.write("   Süre yetmediyse .env'de OLLAMA_TIMEOUT değerini artırıp tekrar deneyin.")
            return
        self.stdout.write(self.style.SUCCESS(f"   Cevap geldi ({time.time() - bas:.1f} sn):"))
        self.stdout.write(f"   {cevap}\n")
        self.stdout.write(self.style.SUCCESS("Bot çalışıyor. Sitede cevapların altında 'Yapay zekâ asistanı (Gemma)' yazacak."))
