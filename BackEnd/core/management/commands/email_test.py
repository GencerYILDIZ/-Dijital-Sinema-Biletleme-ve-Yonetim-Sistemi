"""
Gerçek e-posta (SMTP) ayarlarını dener ve sorun varsa nedenini açıklar.

    python manage.py email_test sizin.adresiniz@gmail.com
"""
import smtplib
import socket

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "SMTP ayarlarıyla belirtilen adrese test e-postası gönderir."

    def add_arguments(self, parser):
        parser.add_argument("alici", help="Test e-postasının gideceği adres")

    def handle(self, *args, **o):
        backend = settings.EMAIL_BACKEND
        self.stdout.write(f"E-posta sistemi : {backend.rsplit('.', 2)[-2]}")
        if "smtp" not in backend:
            self.stdout.write(self.style.WARNING(
                "Şu an e-postalar TERMİNALE yazılıyor (gerçek gönderim kapalı).\n"
                ".env'de EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend satırını açın "
                "(EPOSTA_KURULUMU.txt)."))
            return
        self.stdout.write(f"Sunucu          : {settings.EMAIL_HOST}:{settings.EMAIL_PORT} "
                          f"({'SSL' if settings.EMAIL_USE_SSL else 'TLS' if settings.EMAIL_USE_TLS else 'şifresiz'})")
        self.stdout.write(f"Kullanıcı       : {settings.EMAIL_HOST_USER or '(boş!)'}")
        self.stdout.write(f"Şifre           : {'*' * len(settings.EMAIL_HOST_PASSWORD) if settings.EMAIL_HOST_PASSWORD else '(boş!)'}")
        self.stdout.write(f"Gönderen        : {settings.DEFAULT_FROM_EMAIL}")
        self.stdout.write(f"Alıcı           : {o['alici']}\n")

        mesaj = EmailMultiAlternatives(
            "DuckCine | Test e-postası",
            "Merhaba! Bu e-postayı görüyorsanız DuckCine'in e-posta ayarları çalışıyor. "
            "Doğrulama kodları, biletler ve faturalar bu adresten gelecek.",
            settings.DEFAULT_FROM_EMAIL,
            [o["alici"]],
        )
        mesaj.attach_alternative(
            "<div style='font-family:Arial;padding:20px;background:#1b1530;color:#fff;border-radius:12px'>"
            "<h2 style='color:#a78bfa'>🦆 DuckCine</h2><p>E-posta ayarlarınız <b>çalışıyor</b>. "
            "Doğrulama kodları, biletler ve faturalar bu adresten gelecek.</p></div>", "text/html")
        try:
            mesaj.send(fail_silently=False)
        except smtplib.SMTPAuthenticationError as e:
            self.stdout.write(self.style.ERROR(f"GİRİŞ REDDEDİLDİ: {e.smtp_error.decode(errors='replace')[:200]}"))
            self.stdout.write(
                "Gmail kullanıyorsanız normal Gmail şifreniz ÇALIŞMAZ. Google Hesabı > Güvenlik >\n"
                "2 Adımlı Doğrulama'yı açıp 'Uygulama şifreleri'nden 16 harfli şifre oluşturun ve\n"
                ".env'de EMAIL_HOST_PASSWORD'a BOŞLUKSUZ yazın. EMAIL_HOST_USER tam Gmail adresiniz olmalı.")
            return
        except (socket.gaierror, socket.timeout, TimeoutError, ConnectionRefusedError, OSError) as e:
            self.stdout.write(self.style.ERROR(f"SUNUCUYA BAĞLANILAMADI: {e}"))
            self.stdout.write("EMAIL_HOST / EMAIL_PORT değerlerini ve internet bağlantınızı kontrol edin. "
                              "Gmail: smtp.gmail.com, 587, EMAIL_USE_TLS=True.")
            return
        except smtplib.SMTPException as e:
            self.stdout.write(self.style.ERROR(f"SMTP HATASI: {e}"))
            return
        self.stdout.write(self.style.SUCCESS(
            f"Gönderildi! {o['alici']} gelen kutusunu (ve Spam klasörünü) kontrol edin."))
