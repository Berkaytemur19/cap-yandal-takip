# ÇAP / Yandal Takip Sistemi — Docker imajı
# Oluşturma:  docker build -t cap-yandal-takip .
# Çalıştırma: docker compose up   (ayrıntılar README → "Docker ile çalıştırma")
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_DEBUG=0 \
    DJANGO_STATIK_SUN=1 \
    DJANGO_DB_YOLU=/veri/db.sqlite3 \
    DJANGO_DOSYA_KOKU=/veri/dosyalar

# libmagic1: yüklenen dosyanın türünü içeriğinden anlamak için (python-magic).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libmagic1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /uygulama

# Önce yalnızca paket listesi kopyalanır: kod değişince paketler yeniden kurulmaz (hızlı yeniden oluşturma).
COPY requirements.txt ./
COPY docker/requirements.txt docker/
RUN pip install -r docker/requirements.txt

COPY . .

# CSS dosyaları imaj oluşturulurken toplanır. Bu adım için geçici bir anahtar yeterli (çalışırken kullanılmaz).
RUN DJANGO_SECRET_KEY=yalnizca-imaj-olusturma python manage.py collectstatic --noinput \
    && chmod +x docker/baslat.sh \
    && useradd --create-home --uid 1000 uygulama \
    && mkdir -p /veri \
    && chown uygulama:uygulama /veri

# Uygulama yönetici (root) olarak değil, yetkisiz bir kullanıcıyla çalışır.
USER uygulama

# Veritabanı, yüklenen belgeler ve gizli anahtar bu klasörde durur; konteyner silinse de kaybolmaz.
VOLUME ["/veri"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/giris/', timeout=4)"

CMD ["docker/baslat.sh"]
