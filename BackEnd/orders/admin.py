from django.contrib import admin

from .models import BakiyeHareketi, Bilet, Fatura, GirisAyari, GirisKaydi, KayitliKart, KioskCihazi, Siparis


class BiletInline(admin.TabularInline):
    model = Bilet
    extra = 0
    fields = ("bilet_no", "koltuk", "fiyat", "durum", "rezervasyon_bitis")
    readonly_fields = ("bilet_no", "koltuk", "fiyat", "rezervasyon_bitis")
    can_delete = False


@admin.register(Siparis)
class SiparisAdmin(admin.ModelAdmin):
    list_display = ("siparis_no", "kullanici", "seans", "tutar", "durum", "odeme_tarihi", "olusturma")
    list_filter = ("durum", "saglayici")
    search_fields = ("siparis_no", "kullanici__email", "saglayici_islem_no")
    readonly_fields = ("siparis_no", "olusturma", "saglayici_islem_no", "iade_islem_no")
    inlines = [BiletInline]
    date_hierarchy = "olusturma"


@admin.register(Bilet)
class BiletAdmin(admin.ModelAdmin):
    list_display = ("bilet_no", "kullanici", "seans", "koltuk", "fiyat", "durum")
    list_filter = ("durum", "seans__salon")
    search_fields = ("bilet_no", "kullanici__email", "siparis__siparis_no")
    readonly_fields = ("bilet_no",)


@admin.register(KayitliKart)
class KayitliKartAdmin(admin.ModelAdmin):
    list_display = ("kullanici", "kart_adi", "marka", "son4", "son_kullanma_ay", "son_kullanma_yil", "saglayici")
    readonly_fields = ("token",)


@admin.register(Fatura)
class FaturaAdmin(admin.ModelAdmin):
    list_display = ("numara", "siparis", "tarih", "matrah", "kdv_tutari", "toplam")
    search_fields = ("numara", "siparis__siparis_no")


@admin.register(KioskCihazi)
class KioskCihaziAdmin(admin.ModelAdmin):
    list_display = ("ad", "aktif", "olusturan", "olusturma", "son_kullanim")
    list_filter = ("aktif",)
    readonly_fields = ("anahtar_ozeti", "olusturma", "son_kullanim", "kapatma")


@admin.register(GirisKaydi)
class GirisKaydiAdmin(admin.ModelAdmin):
    list_display = ("zaman", "girilen", "sonuc", "yontem", "kiosk", "gorevli")
    list_filter = ("sonuc", "yontem")
    search_fields = ("girilen", "bilet__bilet_no", "bilet__kullanici__email")
    date_hierarchy = "zaman"


@admin.register(BakiyeHareketi)
class BakiyeHareketiAdmin(admin.ModelAdmin):
    list_display = ("olusturma", "kullanici", "tutar", "tur", "aciklama")
    list_filter = ("tur",)
    search_fields = ("kullanici__email", "kullanici__ad_soyad", "aciklama", "siparis__siparis_no")
    date_hierarchy = "olusturma"


@admin.register(GirisAyari)
class GirisAyariAdmin(admin.ModelAdmin):
    list_display = ("otomatik_sil", "sure_saat")
