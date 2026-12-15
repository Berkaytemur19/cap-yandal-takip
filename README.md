# ÇAP / Yandal Takip Sistemi

Selçuk Üniversitesi Bilgisayar Mühendisliği bölümüne gelen **çift anadal (ÇAP)** ve **yandal (YDP)**
öğrencilerinin ders ilerlemesini takip eden web uygulaması. Ders projesidir; içindeki tüm kişi ve not
verileri **sentetiktir**.

- **Canlı uygulama:** https://berkaytemur.pythonanywhere.com (demo hesapları aşağıda)
- **Tasarım açıklaması** (mimari, veri modeli, kararlar, testler): [`docs/tasarim.md`](docs/tasarim.md)
- **Güvenlik önlemleri ve sızma testi:** [`docs/guvenlik.md`](docs/guvenlik.md)
- Python 3 + Django 5.2, Django şablonları + Bootstrap 5 (Selçuk lacivert-sarı tema), SQLite
- Giriş denemesi sınırı: `django-axes`; dosya türü kontrolü: `python-magic` (Windows'ta `python-magic-bin`)
- Her değişiklik değiştirilemez bir **işlem kaydına** (kim / ne zaman / eski değer / yeni değer) yazılır.

İçindekiler: [Docker ile çalıştırma](#docker-ile-çalıştırma) · [Kurulum (Docker'sız)](#kurulum-windows-powershell) ·
[Demo hesapları](#demo-hesapları) · [Testler](#testler) · [Roller](#roller) · [Canlıya alma](#canlıya-alma-pythonanywhere)

## Docker ile çalıştırma

Gerekenler: **Docker Desktop** (Windows/macOS) veya Docker Engine + Compose (Linux). Başka hiçbir şey kurmanız gerekmez.

```bash
git clone https://github.com/Berkaytemur19/cap-yandal-takip.git
cd cap-yandal-takip
docker compose up --build
```

İlk açılış birkaç dakika sürebilir (imaj oluşturulur). Terminalde `Listening at: http://0.0.0.0:8000` satırı görününce
tarayıcıda **http://localhost:8000/giris/** adresini açın ve [demo hesaplarından](#demo-hesapları) biriyle girin.

| İşlem | Komut |
|---|---|
| Arka planda çalıştırmak | `docker compose up --build -d` |
| Durdurmak | `docker compose down` (veriler korunur) |
| Günlükleri (log) görmek | `docker compose logs -f` |
| Testleri imajın içinde çalıştırmak | `docker compose run --rm -e DJANGO_DEBUG=1 uygulama python manage.py test` |
| Kilitlenen girişi açmak | `docker compose exec uygulama python manage.py axes_reset` |
| Her şeyi silip sıfırdan başlamak | `docker compose down -v` (veritabanı ve belgeler silinir) |

Compose kullanmadan, yalnızca imajla:

```bash
docker build -t cap-yandal-takip .
docker run --rm -p 127.0.0.1:8000:8000 -e DEMO_VERISI=1 -e DJANGO_HTTPS_CEREZ=0 -v cap-veri:/veri cap-yandal-takip
```

İmaj nasıl çalışır:
- Canlı sunucuyla aynı güvenlik ayarları: `DEBUG=0`, üretim web sunucusu (gunicorn), uygulama yönetici (root) olmayan
  bir kullanıcıyla çalışır, sağlık kontrolü (`HEALTHCHECK`) vardır.
- Her açılışta veritabanı tabloları güncellenir (`migrate`). `DEMO_VERISI=1` ise sentetik demo verisi yüklenir.
- Veritabanı, yüklenen belgeler ve gizli anahtar `/veri` biriminde (volume) durur; konteyner silinse de kaybolmaz.
  Gizli anahtar verilmezse ilk açılışta üretilip orada saklanır.
- `DJANGO_HTTPS_CEREZ=0` yalnızca `http://localhost` için gereklidir (güvenli çerezler http'de gönderilmez).
  HTTPS arkasında yayınlanırken bu ayar kaldırılır ve `DJANGO_ALLOWED_HOSTS` alan adıyla verilir.

**Temiz ortam testi:** Her GitHub gönderiminde [`.github/workflows/docker.yml`](.github/workflows/docker.yml) sıfırdan
açılan bir Linux makinesinde imajı oluşturur, imajın içinde tüm testleri çalıştırır, uygulamayı başlatıp sayfaları ve
girişi dener, sızma testini konteynere karşı çalıştırır. Sonuçlar GitHub'da **Actions** sekmesinde.

## Kurulum (Windows, PowerShell)

Docker kullanmadan, doğrudan Python ile. Gerekenler: **Python 3.10 veya üstü** (3.14 ile denendi) ve Git.

```powershell
# 1. Projeyi indir ve klasörüne gir
git clone https://github.com/Berkaytemur19/cap-yandal-takip.git
cd cap-yandal-takip

# 2. Sanal ortamı kur ve paketleri yükle
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Veritabanı tablolarını oluştur
.\.venv\Scripts\python.exe manage.py migrate

# 4. Demo verisini yükle (dersler, protokoller, kural ayarları, demo hesapları, öğrenciler)
.\.venv\Scripts\python.exe manage.py seed_demo

# 5. Sunucuyu başlat
.\.venv\Scripts\python.exe manage.py runserver
```

Tarayıcıda **http://127.0.0.1:8000/giris/** adresini açın. Sunucuyu durdurmak için terminalde `Ctrl+C`.

> Komutlar sanal ortamın Python'unu doğrudan çağırır (`.\.venv\Scripts\python.exe`), böylece
> `Activate.ps1` ve PowerShell çalıştırma ilkesi (execution policy) ayarıyla uğraşmak gerekmez.

**macOS / Linux:** `.\.venv\Scripts\python.exe` yerine `.venv/bin/python` yazın; geri kalan adımlar aynı.
Dosya kontrolü için sistemde libmagic olmalı: macOS'ta `brew install libmagic`, Ubuntu'da `sudo apt install libmagic1`.

## Demo hesapları

`seed_demo` aşağıdaki hesapları açar. **Hepsinin şifresi: `Demo.2026`**

| Kullanıcı adı | Rol | Görebildikleri |
|---|---|---|
| `koordinator` | Koordinatör | Her şey; öğrenci ve ders ekler, kataloğu düzenler |
| `baskan` | Bölüm Başkanı | Öğrenciler ve işlem geçmişi — **yalnızca izler**, değiştiremez |
| `24330101` | Öğrenci — Elif Yılmaz (ÇAP) | Yalnızca kendi kaydı. Kaldığı dersi tekrar alıyor (aynı ders, iki deneme) |
| `25330102` | Öğrenci — Burak Kaya (ÇAP) | Muaf olduğu ders ve gerekçeyle listeden çıkarılmış ders |
| `25330201` | Öğrenci — Zeynep Arslan (YDP) | Yandal öğrencisi |
| `26330202` | Öğrenci — Emre Çelik (YDP) | Yeni kabul, henüz dersi yok |

Öğrencilerin bu dönem kendi girdiği 4 ders **onay bekliyor** durumundadır (koordinatör → "Onay bekleyenler").
Zeynep'in listesinde olmayan bir ders için gönderdiği 1 **ders talebi** yanıt bekler (koordinatör → "Ders talepleri").
Elif'in yüklediği imzalı kayıt formu (sentetik PDF) **onay bekler** (koordinatör → "Belgeler").
Burak'ın geçen dönem (2025-2026 Bahar) notu, not belgesiyle birlikte **onay bekler** (koordinatör → "Onay bekleyenler").
Zeynep'in notu girilecek bir dersi var ama o dönemin not belgesi yok: Zeynep → "Not girişi" önce belgeyi yüklemesini ister.
Burak'ın ana dal GANO'su iki dönem 2.72 altında: **kritik kural uyarısı** (koordinatör → "Uyarılar", Burak → kendi sayfası).
Koordinatörün **3 okunmamış mesajı** var (menüde rozet); Burak'tan istenen **ek belge** (muafiyet formu) yüklenmeyi bekliyor.
Elif'in 5. yarıyıl seçmeli yuvasına **Veri Madenciliği** atanmış; Elif'e protokolün 4. dipnotu (Yapay Zeka), Burak'a 2. dipnotu
(Sinyal İşleme → 5. yarıyıl seçmeli) **muafiyet** olarak uygulanmış. Öğrenci kartında **FORM01** ve **protokol formu** çıktıları var.

- `seed_demo` tekrar çalıştırılabilir: var olan kayıtları atlar, hiçbir şeyi çoğaltmaz.
- Bilinen şifreler kullandığı için yalnızca geliştirme modunda (`DEBUG` açık) çalışır; canlı demo sunucusunda `seed_demo --canli`.
- Kendi yönetici hesabınızı açmak için: `.\.venv\Scripts\python.exe manage.py createsuperuser`
  (rol sorusuna `KOORDINATOR`, `BOLUM_BASKANI` veya `OGRENCI` yazın).

## Testler

```powershell
.\.venv\Scripts\python.exe manage.py test
```

**244 test.** Neyi doğruladıkları [`docs/tasarim.md` → Testler](docs/tasarim.md#6-testler) bölümünde. Başlıcaları:

- **Yetki:** öğrenci URL'deki numarayı değiştirerek başkasının kaydını, formunu, belgesini açamıyor; bölüm başkanı ve
  öğrenci doğrudan POST isteğiyle veri değiştiremiyor (403, veritabanı ve işlem kaydı değişmiyor).
- **Onay ve kayıtlar:** onaylı kayıt kilitli; düzeltme ve iptal gerekçeli; hiçbir kayıt silinmiyor; işlem kaydı
  uygulamadan da doğrudan SQL ile de değiştirilemiyor.
- **Kurallar:** her yönerge kontrolü; yalnızca onaylı kayıtlar sayılıyor; kural değişikliği yeni sürüm (madde ve dayanak
  zorunlu); eski uyarılar yeniden yazılmıyor.
- **Ders takibi:** protokol listesi, seçmeli yuvalar, dipnot muafiyetleri, her deneme ayrı, AKTS özeti, form çıktıları,
  CSV toplu aktarım (önizleme, ya hep ya hiç).
- **Belgeler ve mesajlaşma:** sahte uzantılı, JavaScript'li veya gizli veri taşıyan dosyalar reddediliyor ve diske
  yazılmıyor; sürümler korunuyor; not belgesi yüklenmeden not onaya gönderilemiyor; mesajlar değiştirilemiyor.

Güvenlik testleri (yerel sızma testi, bandit, pip-audit): [`docs/guvenlik.md`](docs/guvenlik.md).

## Roller

| Rol | Yetki |
|---|---|
| **Koordinatör** | Öğrenci ekler ve hesabını açar, ders kataloğunu yönetir, ders kayıtlarını ve belgeleri onaylar / gerekçeyle reddeder, ders taleplerini yanıtlar; öğrenciyle yazışır, ek belge ister, resmî yazı dahil belge yükler; ana dal GANO'sunu kaynağıyla girer; öğrencinin ders listesine gerekçeyle ders ekler / çıkarır; geriye dönük ders kaydı girer; onaylı kaydı gerekçeyle düzeltir veya iptal eder; kural ayarlarını (sürümlü) günceller |
| **Bölüm Başkanı** | Kayıtları, yazışmaları, kural ayarlarını ve işlem geçmişini görür; hiçbir şeyi değiştiremez |
| **Öğrenci** | Yalnızca kendi ders listesini ve ilerlemesini görür; listesinden ders seçer, listesinde olmayan ders için talep gönderir; imzalı form ve transkript yükler; dönem sonu notlarını girer (not belgesi yüklendikten sonra); koordinatörle yazışır, istenen ek belgeleri yükler; kendi kendine kayıt olamaz |

Yetki her sayfada **sunucu tarafında** kontrol edilir (`hesaplar/yetki.py` → `rol_gerekli`); servis
katmanı da aynı kontrolü ayrıca yapar.

## Temel kurallar

- **Hiçbir kayıt silinmez.** Geçersiz kayıt "iptal" olarak işaretlenir; ders kataloğundan ders pasife alınır.
- Öğrencinin girdiği ders kaydı **onay bekliyor** olarak başlar ve onaylanana kadar AKTS hesabına girmez.
  Onaylanan kayıt kilitlenir; düzeltmeyi yalnızca koordinatör gerekçe yazarak yapar.
- Aynı ders birden çok kez alınabilir; her alınış ayrı kayıttır.
- **Ders seçimi:** öğrenci içinde bulunulan dönem ("alındı") veya bir sonraki dönem ("planlandı") için
  ders listesinden seçer; serbest metinle ders giremez. Listesinde olmayan ders için koordinatöre talep
  gönderir; kabul edilirse ders listesine koordinatör tarafından eklenir.
- **Belgeler:** yalnızca PDF, JPG, PNG; en fazla 5 MB. Tür, dosya adına değil içeriğine bakılarak belirlenir.
  Dosyalar `korumali_dosyalar/` klasöründe (web kökü dışında, git'e girmez) rastgele adla saklanır ve yalnızca
  yetki kontrolüyle açılır. Belge silinmez; yeni sürüm yüklenince eskisi kalır.
- Yönerge eşikleri (GANO, AKTS, süre) koda gömülü değildir; **sürümlü kural ayarlarından** gelir.

## Proje yapısı

```
config/                 Django ayarları ve ana URL'ler
hesaplar/               Kullanıcı modeli (rol alanı), rol_gerekli yetki dekoratörü, şifre değiştirme
takip/
  models.py             Ders, protokol, öğrenci, ders denemesi, belge, mesaj, kural ayarı, işlem kaydı
  services.py           Veriyi değiştiren TÜM işlemler buradan geçer ve işlem kaydına yazılır
  kurallar.py           Yönerge kural kontrolleri (yalnızca hesaplar, uyarı üretir)
  csv_aktarim.py        CSV ile toplu aktarım (satırları servis katmanına verir)
  gorunum.py            İşlem kodlarının ve değerlerin Türkçe gösterimi
  views.py              Ekranlar (yalnızca servis katmanını çağırır)
  management/commands/  seed_demo (demo verisi), kural_kontrol (günlük kontrol)
  tests/                Otomatik testler
templates/              Ortak şablonlar (base.html, giriş, Türkçe hata sayfaları)
static/css/selcuk.css   Kurumsal tema (lacivert-sarı)
docs/                   Tasarım açıklaması ve güvenlik belgesi
guvenlik/sizma_testi.py Yerel sızma testi betiği
Dockerfile, docker-compose.yml, docker/   Docker imajı
.github/workflows/      GitHub'da temiz ortam testi
```

## Durum

Final sürümü (Aralık 2026). Hocanın ara sınav geri bildirimindeki 9 başlığın tamamı ele alındı:

- **Ders takibi:** protokol ders listesi, seçmeli yuvalar, 8 protokol dipnotu ve muafiyetler, her denemenin ayrı
  görünmesi, tamamlanan / kalan ders ve AKTS özeti, koordinatörün gerekçeli ders ekleme / çıkarması, katalog düzenleme.
- **Onay ve kayıtlar:** onay bekliyor → onaylandı (kilitli), gerekçeli ret / düzeltme / iptal, silinmeyen kayıtlar,
  değiştirilemez işlem kaydı (bölüm başkanı görür), geriye dönük giriş ve **CSV toplu aktarım**.
- **Yönerge kuralları:** sürümlü kural ayarları (madde ve dayanakla), kalıcı uyarılar, koordinatörün mezuniyet /
  sertifika / kayıt silme kararı, **FORM01** ve protokol formu çıktısı.
- **Belge ve mesajlaşma:** sürümlü belgeler, ek belge isteği, dönem sonu not belgesi şartı, zararlı içerik denetimi,
  yetkili erişim, kalıcı mesajlaşma, mesaja ek, yeni mesaj rozeti.
- **Güvenlik, arayüz, teslim:** sunucu tarafı yetki, Türkçe hata sayfaları, sızma testi; Selçuk kurumsal arayüzü,
  mobil görünüm; Docker imajı ve temiz ortam testi.

Bilinen sınırlar (e-posta bildirimi, antivirüs, SSO) ve yönerge yorumları: [`docs/tasarim.md`](docs/tasarim.md#5-yönerge-yorumları-ve-hocaya-bildirilen-çelişkiler),
[`docs/guvenlik.md`](docs/guvenlik.md#4-bilinen-sınırlar).

## Canlıya alma (PythonAnywhere)

Uygulama PythonAnywhere'in ücretsiz hesabında çalışır. SQLite veritabanı ve yüklenen belgeler kalıcı diskte durur.
Aşağıda `KULLANICI` yerine PythonAnywhere kullanıcı adınızı yazın.

1. **Bash konsolu** (Consoles → Bash):
   ```bash
   git clone https://github.com/Berkaytemur19/cap-yandal-takip.git
   cd cap-yandal-takip
   python3.13 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp .env.ornek .env
   .venv/bin/python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   nano .env    # üretilen anahtarı ve KULLANICI.pythonanywhere.com adresini yazın
   .venv/bin/python manage.py migrate
   .venv/bin/python manage.py collectstatic --noinput
   .venv/bin/python manage.py seed_demo --canli
   ```
2. **Web** sekmesi → *Add a new web app* → *Manual configuration* → Python 3.13.
3. Aynı sayfada:
   - *Virtualenv*: `/home/KULLANICI/cap-yandal-takip/.venv`
   - *Static files*: URL `/static/` → Directory `/home/KULLANICI/cap-yandal-takip/staticfiles`
   - *Force HTTPS*: açık
4. *WSGI configuration file* bağlantısını açın, içeriğini silip şunu yazın:
   ```python
   import os, sys
   yol = '/home/KULLANICI/cap-yandal-takip'
   if yol not in sys.path:
       sys.path.insert(0, yol)
   os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'
   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```
5. Yeşil **Reload** düğmesine basın ve `https://KULLANICI.pythonanywhere.com/giris/` adresini açın.

**Güncelleme** (yeni kodu yayına almak): Bash konsolunda
```bash
cd ~/cap-yandal-takip && cp db.sqlite3 ~/db_yedek_$(date +%Y%m%d_%H%M).sqlite3   # önce yedek
git pull
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py collectstatic --noinput
```
ardından Web sekmesinde **Reload**.

- Ayarlar `.env` dosyasından okunur (`.env.ornek`'e bakın). `DJANGO_DEBUG=0` iken gizli anahtar tanımlanmamışsa uygulama açılmaz. `DJANGO_KORUNAN_HESAPLAR`'daki ortak demo hesaplarının şifresi uygulamadan değiştirilemez.
- `seed_demo --canli` yalnızca sentetik verili demo sunucusu içindir: herkesin bildiği `Demo.2026` şifresini kullanır.
- Ücretsiz hesapta web uygulaması 3 ayda bir Web sekmesinden uzatılmalıdır.
- Tarihe bağlı kurallar (ders almama, azami süre) için **Tasks** sekmesine günlük görev eklenebilir:
  `cd ~/cap-yandal-takip && .venv/bin/python manage.py kural_kontrol`

## Sorun giderme

- **"You have unapplied migration(s)" uyarısı** (ör. yeni bir sürümü çektikten sonra): `.\.venv\Scripts\python.exe manage.py migrate` çalıştırın.
- **Giriş kilitlendi:** şifre 5 kez yanlış girilince hesap 30 dakika kilitlenir. Hemen açmak için:
  `.\.venv\Scripts\python.exe manage.py axes_reset`
- **Temiz başlamak:** sunucuyu durdurun, `db.sqlite3` dosyasını ve `korumali_dosyalar` klasörünü silin, ardından `migrate` ve `seed_demo`
  komutlarını yeniden çalıştırın.
