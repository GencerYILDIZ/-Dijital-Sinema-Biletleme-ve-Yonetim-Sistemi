from django.db import migrations

MODLAR = {"gulmek": "Gülmek", "heyecan": "Heyecan", "duygulanmak": "Duygulanmak", "korku": "Korku", "dusunmek": "Düşünmek"}
KITLELER = {"yalniz": "Yalnız", "arkadas": "Arkadaşlarla", "sevgili": "Sevgiliyle", "aile": "Ailece / çocukla"}


def olustur(apps, schema_editor):
    Etiket = apps.get_model("cinema", "Etiket")
    for slug, ad in MODLAR.items():
        Etiket.objects.update_or_create(slug=slug, defaults={"ad": ad, "grup": "mod"})
    for slug, ad in KITLELER.items():
        Etiket.objects.update_or_create(slug=slug, defaults={"ad": ad, "grup": "kitle"})


class Migration(migrations.Migration):
    dependencies = [("cinema", "0001_initial")]
    operations = [migrations.RunPython(olustur, migrations.RunPython.noop)]
