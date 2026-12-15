# Güvenlik önlemleri ve sızma testi

Bu belge, uygulamada alınan güvenlik önlemlerini ve bunların nasıl test edildiğini anlatır.
**Tüm sızma testleri yalnızca yerel test ortamında** (127.0.0.1, veritabanının kopyası) yapıldı; canlı sunucuya
saldırı denemesi yapılmadı. Test betiği de localhost dışındaki adreslere istek göndermeyi reddeder.

Son çalıştırma: 15 Aralık 2026. Sonuçlar: 44/44 sızma testi kontrolü, 244/244 otomatik test,
bandit 0 bulgu, pip-audit 0 bilinen açık.

## 1. Alınan önlemler

| Tehdit | Önlem | Nerede |
|---|---|---|
| Adresi bilen herkesin sayfaya girmesi | Her view'da sunucu tarafında `@rol_gerekli(...)`: oturum yoksa giriş sayfasına yönlendirir, rol uymuyorsa **403** | `hesaplar/yetki.py` |
| Öğrencinin numarayı değiştirerek başkasının kaydını açması (IDOR) | Öğrenci sayfaları kaydı adresten değil oturumdaki kullanıcıdan bulur; form, belge ve mesaj gibi nesneler açılırken sahiplik kontrol edilir | `takip/views.py` (`_form_ogrencisi`, `belge_dosyasi` ...) |
| Bölüm başkanının veri değiştirmesi | Yazan her view yalnızca koordinatöre açık; ayrıca servis katmanı her yazmada rolü yeniden kontrol eder (iki kat koruma) | `takip/services.py` (`_koordinator_olmali`) |
| Yetkisiz isteğe ham hata sayfası | Türkçe 400/403/404/405/500 ve CSRF sayfaları; teknik ayrıntı göstermez | `templates/`, `takip/middleware.py` |
| CSRF (başka sitenin kullanıcı adına form göndermesi) | Django CSRF ara katmanı tüm POST'larda; durum değiştiren işlemler yalnızca POST (GET → 405); çıkış da POST | `config/settings.py`, `@require_POST` |
| Kaba kuvvetle şifre deneme | django-axes: aynı kullanıcı adı + IP ile **5 hatalı deneme → 30 dakika kilit** (429 yanıtı, Türkçe sayfa) | `AXES_*` ayarları |
| Zayıf şifre | Django şifre denetleyicileri: en az 8 karakter, yaygın şifre listesi, yalnızca rakam olamaz, kullanıcı adına benzer olamaz | `AUTH_PASSWORD_VALIDATORS` |
| Zararlı dosya yükleme | Tür uzantıdan değil **dosyanın ilk baytlarından** (python-magic) belirlenir; yalnızca PDF/JPG/PNG, en çok 5 MB; uzantı içerikle uyuşmalı; **PDF'te betik, otomatik eylem, program başlatma, gömülü dosya** reddedilir (gizlenmiş `#xx` adlar ve sıkıştırılmış akışlar da taranır); **resmin sonuna eklenmiş veri ve gömülü HTML/betik** reddedilir | `services.dosya_kontrol`, `zararli_icerik_kontrolu` |
| Yüklenen dosyaya doğrudan erişim | Dosyalar web kökü **dışında**, rastgele (UUID) adla saklanır; yalnızca yetki kontrolünden geçen view üzerinden indirilir | `KORUMALI_DOSYA_KOKU`, `belge_dosyasi` |
| XSS (sayfaya betik sokma) | Django şablonları tüm çıktıyı kaçışlar; `|safe` kullanılmıyor | şablonlar |
| SQL enjeksiyonu | Tüm sorgular Django ORM ile parametreli; ham SQL yok | — |
| Tıklama hırsızlığı (clickjacking) | `X-Frame-Options: DENY` | `XFrameOptionsMiddleware` |
| Hassas bilgi sızması | Canlıda `DEBUG=0`; gizli anahtar `.env`'de (repoda yok), DEBUG kapalıyken tanımlı değilse uygulama açılmaz; çerezler `Secure` + `HttpOnly`; HTTPS yönlendirme ve HSTS; `nosniff`, `Referrer-Policy: same-origin` | `config/settings.py` |
| Kayıtların sessizce değiştirilmesi | Hiçbir kayıt silinmez (`SilinmezModel`); onaylı kayıt kilitli; işlem kaydı uygulama kodunda **ve veritabanı tetikleyicisiyle** değiştirilemez/silinemez | `takip/models.py`, migration `0010` |
| Ortak demo hesabının şifresinin değiştirilmesi | `DJANGO_KORUNAN_HESAPLAR` listesindeki hesaplarda şifre değiştirme kapalı | `hesaplar/views.py` |
| Bağımlılıklardaki bilinen açıklar | Sürümler sabitlendi (`requirements.txt`); pip-audit ile tarandı | — |

## 2. Yapılan testler

### a) Otomatik testler (`python manage.py test`, 244 test)
Her değişiklikte çalışır. Güvenlikle ilgili olanlar:
- `takip/tests/test_yetki.py`: anonim kullanıcı → giriş sayfası; öğrenci başkasının kartı ve yönetim sayfaları → 403;
  başkan ve öğrencinin POST'ları → 403 ve veri ile işlem kaydı **değişmez**; GET ile durum değiştirme → 405.
- `test_belgeler.py`: sahte uzantılı exe, uzantı-içerik uyuşmazlığı, boyut sınırı, JavaScript'li / gizlenmiş /
  sıkıştırılmış akışlı / gömülü dosyalı PDF, sonuna veri eklenmiş PNG ve JPG reddedilir ve **diske yazılmaz**;
  başkasının belgesi indirilemez.
- `test_servisler.py`: işlem kaydı uygulamadan da, **doğrudan SQL ile de** değiştirilemez ve silinemez.
- `test_formlar.py`, `test_csv_aktarim.py`, `test_ozel_not.py`: öğrenci başkasının formunu açamaz; CSV aktarımı ve özel
  notlar yalnızca koordinatöre açık.
- `test_hata_sayfalari.py`: hata sayfaları Türkçe ve ayrıntısız.

Testlerin gerçekten koruma eksikliğini yakaladığı, ilgili kontrol **geçici olarak bozularak** doğrulandı (yetki
kontrolü, belge sahipliği, transkript şartı, hata sayfası).

### b) Sızma testi betiği (`guvenlik/sizma_testi.py`)
Uygulamaya dışarıdan, saldırgan gibi gerçek HTTP istekleri gönderir. Canlı ayarlarla (`DEBUG=0`, gizli anahtar, güvenli
çerezler) çalışan yerel sunucuya karşı çalıştırıldı. Sonuç: **44/44 kontrol geçti.**

| Bölüm | Denenen saldırı | Sonuç |
|---|---|---|
| Oturumsuz erişim | 9 korumalı adres doğrudan açıldı | Hepsi giriş sayfasına yönlendirdi |
| Yetki aşımı | Öğrenci; başka öğrencinin kartı, formu, işlem geçmişi, kural ayarları, onay ekranı, CSV aktarım | Hepsi 403 (Türkçe, ayrıntısız) |
| IDOR | Öğrenci belge numaralarını sırayla denedi | Başkasının belgesi inmedi |
| Yetki aşımı | Öğrenci geçerli CSRF belirteciyle onay isteği gönderdi | 403 |
| Salt okunur rol | Başkan kayıt silme kararı, kural değişikliği, GANO girişi gönderdi | Hepsi 403 |
| CSRF | Belirteçsiz POST | 403 (Türkçe sayfa) |
| Oturum | GET ile çıkış; oturum çerezinin bayrakları | 405; çerez `HttpOnly`, `Secure`, `SameSite=Lax` |
| Açık yönlendirme | Girişte `next=https://kotu-site.example/` | Dış siteye gitmedi |
| Hata sızması | Olmayan sayfa, `../../etc/passwd`, dosya yolu geçişi | Türkçe 404, ayrıntı yok |
| Başlıklar | X-Frame-Options, nosniff, Referrer-Policy, sunucu sürümü | Hepsi doğru |
| SQL enjeksiyonu | Aramaya `' OR '1'='1' --` | Hata yok, kayıt sızmadı |
| XSS | Mesaja `<script>alert("xss")</script>` | Kaçışlandı, çalışmadı |
| Zararlı yükleme | JavaScript'li PDF, uzantısı .pdf yapılmış exe, PHP betiği | Hepsi reddedildi |
| Zayıf şifre | `12345678`, `password`, `abc`, kullanıcı adına benzer | Hepsi reddedildi |
| Kaba kuvvet | 5 hatalı denemeden sonra doğru şifre | 429, hesap kilitli |

### c) Statik kod analizi: bandit
`bandit -r takip hesaplar config` (testler ve migration'lar hariç): ilk taramada **1 düşük önemli bulgu** çıktı
(`try/except/pass`: her hatayı sessizce yutan blok). Yalnızca beklenen hatayı (`FieldDoesNotExist`) yakalayacak biçimde
düzeltildi. Son tarama: **0 bulgu.**

### d) Bağımlılık taraması: pip-audit
`pip-audit -r requirements.txt`: **bilinen açık yok** (Django 5.2.18, django-axes 8.3.1, python-dotenv 1.2.4).

### e) Django dağıtım denetimi: `manage.py check --deploy`
Canlı ayarlarla çalıştırıldı. Kalan iki uyarı **bilinçli olarak** açık bırakıldı:
- `SECURE_HSTS_INCLUDE_SUBDOMAINS` ve `SECURE_HSTS_PRELOAD`: alan adı `pythonanywhere.com`'un alt alanı ve bize ait değil.
  Tarayıcıların ön yükleme listesine eklemek alan adının sahibinin işi; bu ayarları açmak yanlış olur.

## 3. Sızma testini tekrar çalıştırma (yalnızca yerel)

Testler veri bıraktığı için (mesaj, kilitlenme kaydı) **veritabanının kopyası** üzerinde çalıştırın. Git Bash'te:

```bash
mkdir -p ../sizma && cp db.sqlite3 ../sizma/db.sqlite3          # demo verisi yüklü veritabanının kopyası
DJANGO_DEBUG=0 DJANGO_SECRET_KEY=yerel-test-anahtari-$RANDOM$RANDOM \
DJANGO_DB_YOLU=../sizma/db.sqlite3 DJANGO_DOSYA_KOKU=../sizma/dosyalar \
python manage.py runserver 127.0.0.1:8765 --insecure              # 1. pencerede bırakın
python guvenlik/sizma_testi.py http://127.0.0.1:8765              # 2. pencerede
```

Statik analiz ve bağımlılık taraması:

```bash
pip install bandit pip-audit
bandit -r takip hesaplar config -x "*/tests/*,*/tests.py,*/migrations/*"
pip-audit -r requirements.txt
```

## 4. Bilinen sınırlar

- **E-posta bildirimi yok**: PythonAnywhere ücretsiz hesabında dışarıya SMTP kapalı. Yeni mesaj bildirimi uygulama
  içinde (menü rozeti) gösterilir.
- **Antivirüs taraması yok**: Dosyalar tür, yapı ve tehlikeli içerik bakımından denetlenir; imza tabanlı virüs taraması
  (ör. ClamAV) ücretsiz barındırmada kurulamıyor. Gerçek kullanımda eklenmesi önerilir.
- **İki aşamalı doğrulama yok**: Üniversitenin tek oturum açma (SSO) sistemine bağlanılması önerilir.
- **SQLite**: Tek sunucu için yeterli; yoğun kullanımda PostgreSQL'e geçilmeli (veritabanı tetikleyicisi buna göre
  yeniden yazılmalı).
