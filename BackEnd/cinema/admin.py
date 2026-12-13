from django.contrib import admin
from django.utils import timezone

from .models import Etiket, Film, Koltuk, Salon, Seans, Tur


@admin.register(Tur)
class TurAdmin(admin.ModelAdmin):
    list_display = ("ad", "slug")
    prepopulated_fields = {"slug": ("ad",)}


@admin.register(Etiket)
class EtiketAdmin(admin.ModelAdmin):
    list_display = ("ad", "grup", "slug")
    list_filter = ("grup",)


class SeansInline(admin.TabularInline):
    model = Seans
    extra = 1
    fields = ("salon", "baslangic", "dil", "fiyat", "aktif")


@admin.register(Film)
class FilmAdmin(admin.ModelAdmin):
    list_display = ("ad", "vizyon_durumu", "sure_dk", "yas_siniri", "puan", "etiket_sayisi", "gelecek_seans")
    list_filter = ("vizyon_durumu", "turler", "yas_siniri")
    list_editable = ("vizyon_durumu",)
    search_fields = ("ad", "orijinal_ad", "yonetmen", "oyuncular")
    filter_horizontal = ("turler", "etiketler")
    prepopulated_fields = {"slug": ("ad",)}
    inlines = [SeansInline]
    fieldsets = (
        (None, {"fields": ("ad", "slug", "orijinal_ad", "turler", "sure_dk", "konu")}),
        ("Künye", {"fields": ("yonetmen", "oyuncular", "puan", "yas_siniri")}),
        ("Vizyon", {"fields": ("vizyon_durumu", "vizyon_tarihi", "afis", "afis_url", "fragman_url")}),
        ("Öneri motoru", {"fields": ("etiketler",), "description": "Her filme en az bir 'mod' ve bir 'kitle' etiketi girin."}),
    )

    @admin.display(description="etiket")
    def etiket_sayisi(self, obj):
        return obj.etiketler.count()

    @admin.display(description="gelecek seans")
    def gelecek_seans(self, obj):
        return obj.seanslar.filter(aktif=True, baslangic__gt=timezone.now()).count()


class KoltukInline(admin.TabularInline):
    model = Koltuk
    extra = 0
    fields = ("sira", "numara", "aktif")


@admin.register(Salon)
class SalonAdmin(admin.ModelAdmin):
    list_display = ("ad", "sira_sayisi", "sira_basi_koltuk", "kapasite", "aktif")
    inlines = [KoltukInline]


@admin.register(Seans)
class SeansAdmin(admin.ModelAdmin):
    list_display = ("film", "salon", "baslangic", "dil", "fiyat", "aktif", "satilan")
    list_filter = ("salon", "dil", "aktif", "film")
    date_hierarchy = "baslangic"
    autocomplete_fields = ("film",)
    list_editable = ("fiyat", "aktif")

    @admin.display(description="satılan")
    def satilan(self, obj):
        return obj.biletler.filter(durum="satildi").count()
