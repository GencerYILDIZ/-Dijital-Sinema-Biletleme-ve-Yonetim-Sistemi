# Filmlere "Türkçe dublaj" ve "altyazılı" onay kutuları eklenir.
# Var olan filmlerde bu kutular, filmin şimdiye kadarki seanslarının dillerine göre doldurulur;
# hiç seansı olmayan film "Türkçe dublaj" kabul edilir.

from django.db import migrations, models


def seanslardan_doldur(apps, schema_editor):
    Film = apps.get_model("cinema", "Film")
    Seans = apps.get_model("cinema", "Seans")
    diller = {}
    for film_id, dil in Seans.objects.order_by().values_list("film_id", "dil").distinct():
        diller.setdefault(film_id, set()).add(dil)
    for film in Film.objects.all():
        d = diller.get(film.id)
        if d:
            film.dublaj = "dublaj" in d
            film.altyazi = "altyazi" in d
            film.save(update_fields=["dublaj", "altyazi"])


class Migration(migrations.Migration):

    dependencies = [
        ("cinema", "0004_seans_dil_fragman"),
    ]

    operations = [
        migrations.AddField(
            model_name="film",
            name="altyazi",
            field=models.BooleanField(
                default=False,
                help_text="Orijinal dil + Türkçe altyazı",
                verbose_name="altyazılı",
            ),
        ),
        migrations.AddField(
            model_name="film",
            name="dublaj",
            field=models.BooleanField(default=True, verbose_name="Türkçe dublaj"),
        ),
        migrations.RunPython(seanslardan_doldur, migrations.RunPython.noop),
    ]
