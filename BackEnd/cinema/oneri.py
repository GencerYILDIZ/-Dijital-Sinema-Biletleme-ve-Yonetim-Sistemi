"""
Kural tabanlı film öneri motoru (3 soru).

Puanlama:
  mod eşleşmesi   +3   (filmin "mod" etiketlerinden biri seçilen modla eşleşirse)
  kitle eşleşmesi +2
  süre uygunluğu  +1   ("kısa" seçildiyse ≤ 120 dk; "fark etmez" ise herkes +1)
  bonus           + puan/10 (IMDb benzeri puan; eşitlikleri bozmak için)

Elemeler: vizyonda olmayan, istenen zaman aralığında seansı olmayan,
"ailece/çocukla" seçildiyse yaş sınırı 7'den büyük olan filmler.
"""
from datetime import datetime, time, timedelta

from django.db.models import Prefetch
from django.utils import timezone

from core import dil

from .models import Etiket, Film, Seans

MODLAR = {
    "gulmek": "Gülmek",
    "heyecan": "Heyecan",
    "duygulanmak": "Duygulanmak",
    "korku": "Korku",
    "dusunmek": "Düşünmek",
}
KITLELER = {
    "yalniz": "Yalnız",
    "arkadas": "Arkadaşlarla",
    "sevgili": "Sevgiliyle",
    "aile": "Ailece / çocukla",
}
SURELER = {"kisa": "Kısa (≤ 2 saat)", "farketmez": "Fark etmez"}
ZAMANLAR = {"bugun": "Bugün", "haftasonu": "Bu hafta sonu", "hafta": "Bu hafta"}

# "Neden önerdik?" cümlesi İngilizce site için
NEDEN_EN = {
    "gulmek": "to laugh", "heyecan": "excitement", "duygulanmak": "to get emotional", "korku": "to be scared", "dusunmek": "to think",
    "yalniz": "watching alone", "arkadas": "watching with friends", "sevgili": "watching with your partner", "aile": "watching with family / kids",
}

PUAN_MOD, PUAN_KITLE, PUAN_SURE = 3, 2, 1
COCUK_YAS_SINIRI = 7
KISA_FILM_DK = 120


def sorular():
    return [
        {"id": "mod", "soru": "Bugün nasıl bir modundasın?", "secenekler": _secenek(MODLAR)},
        {"id": "kitle", "soru": "Kiminle izleyeceksin?", "secenekler": _secenek(KITLELER)},
        {"id": "sure", "soru": "Ne kadar vaktin var?", "secenekler": _secenek(SURELER)},
        {"id": "zaman", "soru": "Ne zaman gitmek istersin?", "secenekler": _secenek(ZAMANLAR)},
    ]


def _secenek(d):
    return [{"deger": k, "metin": v} for k, v in d.items()]


def _zaman_araligi(zaman):
    simdi = timezone.localtime()
    bugun = simdi.date()
    tz = simdi.tzinfo
    if zaman == "bugun":
        return simdi, datetime.combine(bugun + timedelta(days=1), time.min, tz)
    if zaman == "haftasonu":
        # Cumartesi 00:00 – Pazartesi 00:00 (bugün hafta sonuysa şimdiden başlar)
        cumartesi = bugun + timedelta(days=(5 - bugun.weekday()) % 7)
        if bugun.weekday() == 6:  # pazar
            cumartesi = bugun - timedelta(days=1)
        bas = max(simdi, datetime.combine(cumartesi, time.min, tz))
        return bas, datetime.combine(cumartesi + timedelta(days=2), time.min, tz)
    return simdi, simdi + timedelta(days=7)


def oner(mod, kitle, sure="farketmez", zaman="hafta", limit=5):
    hatalar = {}
    if mod not in MODLAR:
        hatalar["mod"] = "Geçersiz seçim."
    if kitle not in KITLELER:
        hatalar["kitle"] = "Geçersiz seçim."
    if sure not in SURELER:
        hatalar["sure"] = "Geçersiz seçim."
    if zaman not in ZAMANLAR:
        hatalar["zaman"] = "Geçersiz seçim."
    if hatalar:
        return None, hatalar

    bas, bit = _zaman_araligi(zaman)
    seans_qs = Seans.objects.filter(aktif=True, baslangic__gte=bas, baslangic__lt=bit).select_related("salon")
    filmler = (
        Film.objects.filter(vizyon_durumu=Film.VIZYONDA, seanslar__in=seans_qs)
        .distinct()
        .prefetch_related(
            "etiketler",
            "turler",
            Prefetch("seanslar", queryset=seans_qs.order_by("baslangic"), to_attr="uygun_seanslar"),
        )
    )

    sonuclar = []
    for f in filmler:
        if kitle == "aile" and f.yas_siniri > COCUK_YAS_SINIRI:
            continue
        etiketler = {e.slug for e in f.etiketler.all()}
        puan, nedenler = 0, []
        en = dil.ingilizce_mi()
        if mod in etiketler:
            puan += PUAN_MOD
            nedenler.append(f"because you wanted {NEDEN_EN[mod]}" if en else f"{MODLAR[mod].lower()} istediğin için")
        if kitle in etiketler:
            puan += PUAN_KITLE
            nedenler.append(f"good for {NEDEN_EN[kitle]}" if en else f"{KITLELER[kitle].lower()} izlemeye uygun")
        if sure == "farketmez" or f.sure_dk <= KISA_FILM_DK:
            puan += PUAN_SURE
            if sure == "kisa":
                nedenler.append(f"{f.sure_dk} minutes, fits your time" if en else f"{f.sure_dk} dakika, vaktine uygun")
        if puan <= PUAN_SURE:  # ne mod ne kitle tuttu → önerme
            continue
        ilk = f.uygun_seanslar[0]
        yerel = timezone.localtime(ilk.baslangic)
        neden = ("Why did we recommend it? " if en else "Neden önerdik? ") + ", ".join(nedenler).capitalize() + "."
        sonuclar.append(
            {
                "film": f.to_dict(),
                "puan": puan,
                "toplam_puan": round(puan + float(f.puan) / 10, 2),
                "neden": neden,
                "ilk_seans": {"id": ilk.id, "tarih": yerel.strftime("%d.%m.%Y"), "saat": yerel.strftime("%H:%M"),
                              "salon": ilk.salon.ad},
                "seans_sayisi": len(f.uygun_seanslar),
            }
        )
    sonuclar.sort(key=lambda r: r["toplam_puan"], reverse=True)
    return sonuclar[:limit], None


def etiketleri_olustur():
    """Seed ve migration için standart etiket seti."""
    for slug, ad in MODLAR.items():
        Etiket.objects.update_or_create(slug=slug, defaults={"ad": ad, "grup": Etiket.GRUP_MOD})
    for slug, ad in KITLELER.items():
        Etiket.objects.update_or_create(slug=slug, defaults={"ad": ad, "grup": Etiket.GRUP_KITLE})
