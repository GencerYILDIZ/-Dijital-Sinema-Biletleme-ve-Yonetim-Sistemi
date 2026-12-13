from django.contrib import admin

from .models import SSS, DestekMesaji, DestekYaniti


@admin.register(SSS)
class SSSAdmin(admin.ModelAdmin):
    list_display = ("soru", "kategori", "sira", "aktif", "kisisel_bilgi")
    list_filter = ("kategori", "aktif")
    list_editable = ("sira", "aktif")
    filter_horizontal = ("ilgili",)
    search_fields = ("soru", "cevap")


class DestekYanitiInline(admin.TabularInline):
    model = DestekYaniti
    extra = 0
    fields = ("tarih", "yazan", "yazar", "metin", "okundu")
    readonly_fields = ("tarih",)


@admin.register(DestekMesaji)
class DestekMesajiAdmin(admin.ModelAdmin):
    inlines = [DestekYanitiInline]
    list_display = ("konu", "ad", "email", "durum", "tarih")
    list_filter = ("durum",)
    list_editable = ("durum",)
    search_fields = ("konu", "mesaj", "email")
    readonly_fields = ("kullanici", "ad", "email", "konu", "mesaj", "tarih")
