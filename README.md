# ÇAP / Yandal Takip Sistemi

Selçuk Üniversitesi Bilgisayar Mühendisliği bölümüne gelen **çift anadal (ÇAP)** ve **yandal (YDP)**
öğrencilerinin ders ilerlemesini takip eden web uygulaması. Ders projesidir; içindeki tüm kişi ve not
verileri **sentetiktir**.

- Python 3 + Django 5.2, Django şablonları + Bootstrap 5, SQLite
- Giriş denemesi sınırı: `django-axes`
- Dosya türü kontrolü: `python-magic` (Windows'ta `python-magic-bin`, libmagic içinde gelir)
- Her değişiklik değiştirilemez bir **işlem kaydına** (kim / ne zaman / eski değer / yeni değer) yazılır.

## Kurulum (Windows, PowerShell)

Gerekenler: **Python 3.10 veya üstü** (3.14 ile denendi) ve Git.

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

- `seed_demo` tekrar çalıştırılabilir: var olan kayıtları atlar, hiçbir şeyi çoğaltmaz.
- Bilinen şifreler kullandığı için yalnızca geliştirme modunda (`DEBUG` açık) çalışır; canlı demo sunucusunda `seed_demo --canli`.
- Kendi yönetici hesabınızı açmak için: `.\.venv\Scripts\python.exe manage.py createsuperuser`
  (rol sorusuna `KOORDINATOR`, `BOLUM_BASKANI` veya `OGRENCI` yazın).

## Testler

```powershell
.\.venv\Scripts\python.exe manage.py test
```

177 test; şunları doğrular:

- **Servis katmanı:** iş kuralları (onay kilidi, gerekçe zorunluluğu, silme yasağı, kural ayarı sürümleri).
- **Ekranlar:** her rol kendi sayfalarını açabiliyor; öğrenci ekleme ve katalog işlemleri çalışıyor.
- **Yetki:** öğrenci URL'deki numarayı değiştirerek başkasının kaydını açamıyor; bölüm başkanı ve öğrenci
  doğrudan POST isteğiyle veri değiştiremiyor (403, veritabanı ve işlem kaydı değişmiyor).
- **Ders seçimi ve talepler:** öğrenci yalnızca kendi listesinden ve izin verilen dönemlerde seçebiliyor;
  talep kabul edilince ders listeye ekleniyor; öğrenci ve bölüm başkanı talep yanıtlayamıyor.
- **Belgeler:** uzantısı `.pdf` yapılmış `.exe` gibi sahte dosyalar ve büyük dosyalar reddediliyor, diske
  yazılmıyor; yeni sürüm eskisini silmiyor; öğrenci başkasının belgesini açamıyor, giriş yapmayan hiç açamıyor.
- **Koordinatör işlemleri:** GANO (kaynağıyla) girilir; listeye gerekçeyle ders eklenir/çıkarılır, geçilmiş ders
  çıkarılamaz; onaylı kayıt yalnızca gerekçeyle düzeltilir (eski/yeni değer işlem kaydında) veya iptal edilir, silinmez;
  kural ayarında yeni değer yeni sürüm olur, eskisi kalır; bölüm başkanı ve öğrenci bunların hiçbirini yapamaz.
- **Not girişi:** ÇAP/YDP not belgesi (transkript) yüklenmeden — ya da reddedilmişse — not onaya gönderilemez;
  ana dal transkripti yetmez; onaylanana kadar not hesaba girmez; reddedilen giriş gerekçesiyle kalır; yalnızca
  onaylı “alındı” kaydına ve dönemi gelmiş derse not girilir; öğrenci başkasının kaydına not giremez.
- **Mesajlaşma ve ek belge isteği:** mesaj değiştirilemez ve silinemez; ek dosya belgelerle aynı kontrolden geçer;
  öğrenci yalnızca kendi yazışmasını ve ekini görür; bölüm başkanı okur ama yazamaz, okundu bilgisini değiştirmez;
  okunmamış mesaj rozeti; istek bekliyor → yüklendi → onaylandı / reddedildi olarak izlenir, reddedilince yeni sürüm
  yüklenir; başka öğrenci isteğe yanıt veremez; resmî yazıyı yalnızca koordinatör yükler.
- **Kural kontrolleri:** ÇAP GANO (ilk düşüş uyarı, ikinci düşüş / alt sınır altı kritik), üst üste ders almama,
  azami süre, mezuniyet şartı; YDP ders planı alt sınırı, ana dal GANO, yandal ortalaması (üst üste iki dönem),
  sertifika şartı; yalnızca onaylı kayıtlar sayılır; aynı sonuç yeni uyarı açmaz; kural değişince eski uyarı
  yeniden yazılmaz, kapatılır; karar gerekçesiz verilemez ve öğrenci programına uygun olmalıdır.
- **Demo verisi:** `seed_demo` beklenen veriyi kuruyor ve ikinci çalıştırmada çoğaltmıyor.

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
hesaplar/               Kullanıcı modeli (rol alanı) ve rol_gerekli yetki dekoratörü
takip/
  models.py             Ders, protokol, öğrenci, ders denemesi, kural ayarı, işlem kaydı
  services.py           Veriyi değiştiren TÜM işlemler buradan geçer ve işlem kaydına yazılır
  views.py              Ekranlar (yalnızca servis katmanını çağırır)
  management/commands/  seed_demo komutu
  tests/                Testler
templates/              Ortak şablonlar (base.html, giriş, 403)
```

## Durum

İlk sürüm (Ekim 2026): giriş ve roller, öğrenci ekleme, ders kataloğu, öğrenci ders listesi ve AKTS
özeti, işlem geçmişi, demo verisi. Sonra eklenenler: onay / ret ekranı, öğrencinin ders seçimi ve ders talepleri, belge yükleme ve inceleme,
koordinatörün öğrenci kartı işlemleri (GANO, ders listesi, geriye dönük kayıt, düzeltme / iptal), kural ayarları ekranı,
öğrencinin dönem sonu not girişi (ÇAP/YDP not belgesi şartıyla) ve koordinatörün not onayı,
koordinatör ↔ öğrenci mesajlaşma (ekli dosya, okunmamış rozeti), ek belge isteği ve koordinatörün belge yüklemesi,
yönerge kural kontrolleri (kalıcı, sürümlü uyarılar) ve koordinatörün mezuniyet / sertifika / kayıt silme kararı.

Henüz yapılmayanlar:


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
cd ~/cap-yandal-takip && git pull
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
