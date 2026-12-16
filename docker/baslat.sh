#!/bin/sh
# Konteyner her başladığında çalışır: veritabanını hazırlar, istenirse demo verisini yükler, sunucuyu başlatır.
set -e

mkdir -p /veri/dosyalar

# Gizli anahtar verilmemişse bir kez üretilir ve kalıcı klasörde saklanır (konteyner yeniden kurulsa da oturumlar bozulmaz).
if [ -z "$DJANGO_SECRET_KEY" ]; then
    if [ ! -s /veri/gizli_anahtar ]; then
        python -c "import secrets; print(secrets.token_urlsafe(50))" > /veri/gizli_anahtar
        chmod 600 /veri/gizli_anahtar
    fi
    DJANGO_SECRET_KEY="$(cat /veri/gizli_anahtar)"
    export DJANGO_SECRET_KEY
fi

python manage.py migrate --noinput

if [ "$DEMO_VERISI" = "1" ]; then
    # Yalnızca sentetik verili deneme kurulumu için: herkesin bildiği Demo.2026 şifresiyle hesaplar açar.
    python manage.py seed_demo --canli
fi

# gthread: tarayıcının önceden açıp boş beklettiği bağlantı sunucuyu kilitlemesin (sync işçide 30 sn sonra 500 veriyordu).
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --worker-class gthread --threads 4 --access-logfile - --error-logfile -
