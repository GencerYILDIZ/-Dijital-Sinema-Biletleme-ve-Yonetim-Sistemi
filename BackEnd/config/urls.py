"""
DuckCine URL'leri. Django tek bir HTML sayfası (/) sunar; ön yüz geri kalan her şeyi
/api/ altındaki uçlara fetch ile gidip JSON alarak yapar (sayfa yenilenmez).
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from accounts import views as hesap
from cinema import views as sinema
from accounts import yonetim as kullanici_yonetim
from cinema import istatistik, salon_yonetim, yonetim
from core import views as core
from orders import giris_views as giris
from orders import views as siparis
from support import views as destek

admin.site.site_header = "DuckCine Yönetim Paneli"
admin.site.site_title = "DuckCine Admin"
admin.site.index_title = "Film, seans ve satış yönetimi"

api = [
    path("saglik/", core.saglik),
    # Üyelik
    path("auth/csrf/", hesap.csrf),
    path("auth/kayit/", hesap.kayit),
    path("auth/dogrula/", hesap.email_dogrula),
    path("auth/giris/", hesap.giris),
    path("auth/2fa/", hesap.iki_fa),
    path("auth/kod-tekrar/", hesap.kod_tekrar),
    path("auth/cikis/", hesap.cikis),
    path("auth/ben/", hesap.ben),
    path("auth/profil/", hesap.profil),
    path("auth/sifre-degistir/", hesap.sifre_degistir),
    path("auth/2fa-ayar/", hesap.iki_fa_ayar),
    path("auth/sifre-sifirla/", hesap.sifre_sifirla),
    path("auth/sifre-sifirla/onay/", hesap.sifre_sifirla_onay),
    # Filmler ve seanslar
    path("filmler/", sinema.filmler),
    path("filmler/<int:pk>/", sinema.film_detay),
    path("filmler/<int:pk>/seanslar/", sinema.film_seanslari),
    path("turler/", sinema.turler),
    path("seanslar/<int:pk>/koltuklar/", sinema.koltuklar),
    path("oneri/", sinema.oneri),
    # Rezervasyon, ödeme, kartlar
    path("rezervasyon/", siparis.rezervasyon),
    path("rezervasyon/<str:siparis_no>/", siparis.rezervasyon_detay),
    path("odeme/", siparis.odeme),
    path("odeme/sandbox/kart-token/", siparis.sandbox_kart_token),
    path("kartlar/", siparis.kartlar),
    path("kartlar/<int:pk>/", siparis.kart_sil),
    # Biletler
    path("biletler/", siparis.biletler),
    path("bakiye/", siparis.bakiye),
    path("biletler/gecmis/", siparis.gecmisi_temizle),
    path("biletler/<int:pk>/iptal/", siparis.bilet_iptal),
    path("biletler/<int:pk>/fatura/", siparis.fatura),
    path("biletler/<int:pk>/qr/", giris.bilet_qr),
    path("biletler/<int:pk>/e-bilet/", giris.bilet_ebilet),
    path("yasal/<str:tip>/", siparis.yasal),
    # Bildirimler
    path("bildirimler/", hesap.bildirimler),
    path("bildirimler/okundu/", hesap.bildirim_okundu),
    path("bildirimler/<int:pk>/", hesap.bildirim_sil),
    # Destek
    path("destek/", destek.destek_mesaji),
    path("destek/sorular/", destek.sorular),
    path("destek/bot/", destek.bot),
    path("destek/taleplerim/", destek.taleplerim),
    path("destek/taleplerim/<int:pk>/", destek.talebim),
    # Admin Paneli: film ve seans yönetimi (sadece yetkili)
    path("admin/meta/", yonetim.meta),
    path("admin/filmler/", yonetim.filmler),
    path("admin/filmler/<int:pk>/", yonetim.film),
    path("admin/filmler/<int:pk>/seanslar/", yonetim.film_seanslari),
    path("admin/salonlar/", salon_yonetim.salonlar),
    path("admin/salonlar/<int:pk>/", salon_yonetim.salon),
    path("admin/salonlar/<int:pk>/koltuklar/", salon_yonetim.salon_koltuklar),
    path("admin/salonlar/<int:pk>/duzen/", salon_yonetim.salon_duzen),
    path("admin/seanslar/", yonetim.seans_ekle),
    path("admin/seanslar/toplu-sil/", yonetim.seans_toplu_sil),
    path("admin/seanslar/<int:pk>/", yonetim.seans),
    path("admin/istatistik/", istatistik.istatistik),
    path("admin/kullanicilar/", kullanici_yonetim.kullanicilar),
    path("admin/kullanicilar/<int:pk>/", kullanici_yonetim.kullanici),
    path("admin/kullanicilar/<int:pk>/sifre-sifirla/", kullanici_yonetim.sifre_sifirla),
    path("admin/destek/", destek.admin_mesajlar),
    path("admin/destek/<int:pk>/", destek.admin_mesaj),
    path("admin/destek/<int:pk>/yanit/", destek.admin_yanit),
    # Salon girişi: bilet doğrulama, kiosklar, giriş kayıtları
    path("admin/girisler/", giris.admin_girisler),
    path("admin/girisler/temizle/", giris.admin_girisler_temizle),
    path("admin/girisler/kaldirilan/", giris.admin_girisler_kaldirilan),
    path("admin/girisler/geri-al/", giris.admin_girisler_geri_al),
    path("admin/girisler/kalici-sil/", giris.admin_girisler_kalici_sil),
    path("admin/girisler/ayar/", giris.admin_girisler_ayar),
    path("admin/bilet-dogrula/", giris.admin_bilet_dogrula),
    path("admin/kiosklar/", giris.admin_kiosklar),
    path("admin/kiosklar/<int:pk>/", giris.admin_kiosk),
    path("admin/kiosklar/<int:pk>/kapat/", giris.admin_kiosk_kapat),
    path("admin/kiosklar/<int:pk>/duraklat/", giris.admin_kiosk_duraklat),
    path("admin/kiosklar/<int:pk>/ac/", giris.admin_kiosk_ac),
    # Kiosk (salon önü bilgisayarı; X-Kiosk-Anahtar başlığıyla)
    path("kiosk/durum/", giris.kiosk_durum),
    path("kiosk/dogrula/", giris.kiosk_dogrula),
    path("kiosk/cikis/", giris.kiosk_cikis),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(api)),
    path("video/<str:ad>", core.video, name="video"),   # arka plan videosu (iPhone için parça destekli)
    path("", core.index, name="index"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
