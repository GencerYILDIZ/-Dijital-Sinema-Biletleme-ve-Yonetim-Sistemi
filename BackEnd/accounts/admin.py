from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Bildirim, DogrulamaKodu, Kullanici


@admin.register(Kullanici)
class KullaniciAdmin(UserAdmin):
    list_display = ("username", "ad_soyad", "email", "email_dogrulandi", "iki_fa_aktif", "is_staff", "date_joined")
    list_filter = ("is_staff", "is_active", "email_dogrulandi", "iki_fa_aktif")
    search_fields = ("username", "ad_soyad", "email")
    ordering = ("-date_joined",)
    fieldsets = UserAdmin.fieldsets + (
        ("DuckCine", {"fields": ("ad_soyad", "avatar", "telefon", "email_dogrulandi", "iki_fa_aktif",
                                 "kvkk_onay_tarihi", "sozlesme_onay_tarihi")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "email", "ad_soyad", "password1", "password2")}),
    )


@admin.register(Bildirim)
class BildirimAdmin(admin.ModelAdmin):
    list_display = ("kullanici", "tur", "baslik", "okundu", "tarih")
    list_filter = ("tur", "okundu")
    search_fields = ("kullanici__email", "baslik", "metin")


@admin.register(DogrulamaKodu)
class DogrulamaKoduAdmin(admin.ModelAdmin):
    list_display = ("kullanici", "amac", "olusturma", "bitis", "deneme", "kullanildi")
    list_filter = ("amac", "kullanildi")
    readonly_fields = ("kod_hash",)
