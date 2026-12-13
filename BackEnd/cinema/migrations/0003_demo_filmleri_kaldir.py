"""
İlk sürümdeki iki uydurma demo filmi ("Tam Gaz Tatil", "Bodrum Katı") kaldırır.
Bu filmlere hiç bilet/sipariş bağlı değilse tamamen silinir; bağlıysa satış kayıtları
korunsun diye arşive alınır ve seansları satışa kapatılır.
"""
from django.db import migrations

DEMO_FILMLER = ["Tam Gaz Tatil", "Bodrum Katı"]


def kaldir(apps, schema_editor):
    Film = apps.get_model("cinema", "Film")
    Seans = apps.get_model("cinema", "Seans")
    Bilet = apps.get_model("orders", "Bilet")
    Siparis = apps.get_model("orders", "Siparis")
    for film in Film.objects.filter(ad__in=DEMO_FILMLER):
        seanslar = Seans.objects.filter(film=film)
        satis_var = Bilet.objects.filter(seans__in=seanslar).exists() or Siparis.objects.filter(seans__in=seanslar).exists()
        if satis_var:
            seanslar.update(aktif=False)
            film.vizyon_durumu = "arsiv"
            film.save(update_fields=["vizyon_durumu"])
        else:
            film.delete()


class Migration(migrations.Migration):
    dependencies = [("cinema", "0002_oneri_etiketleri"), ("orders", "0001_initial")]
    operations = [migrations.RunPython(kaldir, migrations.RunPython.noop)]
