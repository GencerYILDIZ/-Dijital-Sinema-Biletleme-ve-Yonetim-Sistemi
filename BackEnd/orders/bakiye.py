"""
Site bakiyesi. Kullanıcı biletini iptal edince ücret karta değil site bakiyesine döner;
bakiye sonraki bilet alımlarında kullanılır (tamamı veya bir kısmı). Para siteden çıkmaz.
Bakiye ayrı bir alanda tutulmaz: hareketlerin toplamıdır, böylece her kuruşun kaydı vardır.
Aynı anda iki işlem bakiyeyi yanlış hesaplamasın diye kullanıcı satırı kilitlenir.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Sum

from .models import BakiyeHareketi


def bakiye(kullanici):
    toplam = BakiyeHareketi.objects.filter(kullanici=kullanici).aggregate(t=Sum("tutar"))["t"]
    return (toplam or Decimal("0")).quantize(Decimal("0.01"))


def kilitle(kullanici):
    """transaction.atomic içinde çağrılır: kullanıcının bakiye işlemlerini sıraya sokar."""
    get_user_model().objects.select_for_update().filter(pk=kullanici.pk).first()


def hareket(kullanici, tutar, tur, aciklama="", siparis=None, bilet=None):
    return BakiyeHareketi.objects.create(
        kullanici=kullanici, tutar=Decimal(tutar), tur=tur, aciklama=aciklama[:200], siparis=siparis, bilet=bilet
    )
