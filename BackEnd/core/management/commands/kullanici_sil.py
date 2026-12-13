"""
Bir kullanıcıyı ORM üzerinden, bağlı tüm kayıtlarıyla (bilet, sipariş, fatura, kayıtlı kart,
bildirim, doğrulama kodu) birlikte siler. Test hesabını silip aynı e-postayla yeniden
kayıt olmak için kullanılır.

    python manage.py kullanici_sil ornek@mail.com
    python manage.py kullanici_sil ornek@mail.com --evet     (onay sormadan)
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from accounts.yonetim import kullaniciyi_sil
from orders.models import Bilet, Siparis


class Command(BaseCommand):
    help = "Kullanıcıyı bağlı kayıtlarıyla birlikte siler."

    def add_arguments(self, parser):
        parser.add_argument("kimlik", help="E-posta veya kullanıcı adı")
        parser.add_argument("--evet", action="store_true", help="Onay sormadan sil")

    def handle(self, *args, **o):
        User = get_user_model()
        kimlik = o["kimlik"].strip()
        u = User.objects.filter(email__iexact=kimlik).first() or User.objects.filter(username__iexact=kimlik).first()
        if not u:
            raise CommandError(f"'{kimlik}' ile kayıtlı kullanıcı bulunamadı.")
        if u.is_superuser:
            raise CommandError("Süper kullanıcı (admin) bu komutla silinemez.")

        siparisler = Siparis.objects.filter(kullanici=u)
        self.stdout.write(f"Kullanıcı : {u.ad_soyad} <{u.email}> (id={u.id})")
        self.stdout.write(
            f"Silinecek : {siparisler.count()} sipariş, {Bilet.objects.filter(kullanici=u).count()} bilet, "
            f"{u.kartlar.count()} kart, {u.bildirimler.count()} bildirim"
        )
        if not o["evet"] and input("Silinsin mi? (e/h): ").strip().lower() not in ("e", "evet", "y"):
            self.stdout.write("Vazgeçildi.")
            return

        # Satış kayıtları PROTECT ile korunduğu için önce onlar silinir (accounts/yonetim.py)
        kullaniciyi_sil(u)
        self.stdout.write(self.style.SUCCESS(f"Silindi. '{u.email}' ile yeniden kayıt olabilirsiniz."))
