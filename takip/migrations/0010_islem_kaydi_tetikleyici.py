"""İşlem kaydını veritabanı düzeyinde de değiştirilemez yapar.

Uygulama kodu (IslemKaydi.save/delete ve QuerySet.update/delete) zaten engelliyor; bu tetikleyiciler,
veritabanı dosyasına doğrudan SQL ile bağlanan biri için de UPDATE ve DELETE'i reddeder.
"""

from django.db import migrations

TETIKLEYICILER = [
    ("islem_kaydi_guncellenemez", "UPDATE"),
    ("islem_kaydi_silinemez", "DELETE"),
]


def ekle(apps, schema_editor):
    if schema_editor.connection.vendor != 'sqlite':
        return
    for ad, olay in TETIKLEYICILER:
        schema_editor.execute(
            f"CREATE TRIGGER IF NOT EXISTS {ad} BEFORE {olay} ON takip_islemkaydi "
            f"BEGIN SELECT RAISE(ABORT, 'İşlem kayıtları değiştirilemez ve silinemez.'); END;"
        )


def kaldir(apps, schema_editor):
    if schema_editor.connection.vendor != 'sqlite':
        return
    for ad, _ in TETIKLEYICILER:
        schema_editor.execute(f"DROP TRIGGER IF EXISTS {ad};")


class Migration(migrations.Migration):
    dependencies = [('takip', '0009_kural_dayanagi')]
    operations = [migrations.RunPython(ekle, kaldir)]
