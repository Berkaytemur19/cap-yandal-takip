# Tasarım açıklaması

ÇAP / Yandal Takip Sistemi, Selçuk Üniversitesi Bilgisayar Mühendisliği bölümüne **kabul edilmiş** çift anadal (ÇAP)
ve yandal (YDP) öğrencilerinin ders ilerlemesini, belgelerini ve yönerge şartlarını takip eder. Başvuru değerlendirme
ve öğrenci seçimi sistemin dışındadır: koordinatör kabul edilen öğrenciyi sisteme ekler (tek tek ya da CSV ile).

- Canlı uygulama: https://berkaytemur.pythonanywhere.com
- Kaynak kod: https://github.com/Berkaytemur19/cap-yandal-takip
- Güvenlik önlemleri ve sızma testi: [`docs/guvenlik.md`](guvenlik.md)

## 1. Mimari

```
Tarayıcı ──HTTPS──> Web sunucusu (PythonAnywhere / Docker'da gunicorn)
                         │
                    Django uygulaması
   ┌──────────────────────────────────────────────────────────────┐
   │ Ara katmanlar: oturum, CSRF, tıklama hırsızlığı, axes (kilit) │
   │                                                              │
   │ views.py      Ekranlar. Her view'da @rol_gerekli ile yetki;    │
   │               nesne sahipliği kontrolü. VERİ YAZMAZ.          │
   │      │                                                       │
   │ services.py   TEK YAZMA KAPISI. Her değişiklik buradan geçer: │
   │               rol kontrolü (ikinci kez) → iş kuralı → kayıt   │
   │               → işlem kaydı → kural kontrolü                  │
   │      │                    │                                  │
   │ models.py            kurallar.py  Saf hesap: yönerge kontrolleri│
   │ (silinmez modeller)  csv_aktarim.py  CSV satırlarını servise verir│
   └──────┬───────────────────────────────────────────────────────┘
          │
     SQLite veritabanı          korumali_dosyalar/ (web kökü dışında, UUID adlı belgeler)
```

**Neden böyle?**
- **Tek yazma kapısı (`services.py`)**: Ekran, CSV aktarımı ve demo verisi aynı fonksiyonları çağırır. Bu yüzden
  iş kuralı, yetki ve işlem kaydı **tek yerde** yazılır ve atlanamaz. İleride OBİS bağlantısı da bu katmana bağlanır.
- **İki kat yetki**: View rolü kontrol eder, servis de yeniden kontrol eder. Bir view'da hata yapılsa bile veri korunur.
- **Kurallar ayrı modülde (`kurallar.py`)**: Yalnızca hesap yapar, veri yazmaz; sonucu servis katmanı uyarı olarak saklar.
  Böylece testi kolaydır ve "sistem uyarır, karar koordinatörde" ilkesi kodda da ayrıdır.

**Teknolojiler:** Python 3.13/3.14, Django 5.2, Django şablonları + Bootstrap 5.3 (kurumsal lacivert-sarı tema,
`static/css/selcuk.css`), SQLite, django-axes (giriş kilidi), python-magic (dosya türü), python-dotenv (ayarlar).
Docker imajında ek olarak gunicorn ve whitenoise.

## 2. Roller ve çerçeve

| Rol | Ne yapar | Ne yapamaz |
|---|---|---|
| **Koordinatör** | Öğrenci ekler (tek tek / CSV), hesabını açar; kayıt, not ve belgeleri onaylar veya gerekçeyle reddeder; ek belge ister; ders listesine gerekçeyle ders ekler/çıkarır, seçmeli yuvaya ders atar, dipnot muafiyeti uygular; geriye dönük kayıt girer; onaylı kaydı gerekçeyle düzeltir veya iptal eder; kataloğu ve kural ayarlarını yönetir; mezuniyet / sertifika / kayıt silme kararını verir; özel not yazar | Kayıt silemez; işlem kaydını değiştiremez |
| **Öğrenci** | Yalnızca kendi kaydını görür; listesinden ders seçer, listede olmayan ders için talep gönderir; not girer (not belgesi yükledikten sonra); belge yükler; koordinatörle yazışır; FORM01 ve protokol formunu yazdırır | Başkasının verisini göremez; kendi kendine kayıt olamaz; onaylı kaydı değiştiremez; koordinatörün özel notunu göremez |
| **Bölüm başkanı** | Tüm öğrencileri, yazışmaları, uyarıları, kural ayarlarını ve işlem geçmişini **izler** | Hiçbir veriyi değiştiremez (her yazma isteği 403) |

## 3. Veri modeli

Tüm modeller `SilinmezModel`'den türer: `delete()` hata verir. Geçersiz kayıt **iptal** olarak işaretlenir.

```mermaid
erDiagram
    Kullanici ||--o| Ogrenci : "hesabı"
    Protokol ||--|{ ProtokolDersi : "ders listesi"
    Protokol ||--o{ ProtokolDipnotu : "dipnotlar"
    Ders ||--o{ ProtokolDersi : ""
    Ders |o--o{ Ders : "seçmeli havuz"
    Ogrenci }o--|| Protokol : "uygulanan protokol"
    Ogrenci ||--|{ OgrenciDers : "ders listesi"
    OgrenciDers }o--|| Ders : "ders veya seçmeli yuva"
    OgrenciDers ||--o{ DersDenemesi : "her alınış ayrı"
    DersDenemesi }o--|| AkademikDonem : ""
    DersDenemesi ||--o{ NotGirisi : "not onay bekler"
    Ogrenci ||--o{ DipnotMuafiyeti : ""
    Ogrenci ||--o{ AnaDalGanoKaydi : "kaynağıyla"
    Ogrenci ||--o{ Belge : "sürümlü"
    Ogrenci ||--o{ BelgeIstegi : "ek belge"
    Ogrenci ||--o{ Mesaj : "yazışma"
    Ogrenci ||--o{ OzelNot : "öğrenci görmez"
    Ogrenci ||--o{ DersTalebi : ""
    Ogrenci ||--o{ KuralUyarisi : ""
    KuralAyari ||--o{ KuralUyarisi : "kullanılan sürüm"
    IslemKaydi }o--|| Kullanici : "kim"
```

| Model | Görevi | Önemli kurallar |
|---|---|---|
| `Ders` | Ders kataloğu | Silinmez, pasife alınır. Seçmeli dersler bir **havuza** (ör. "5. Yarıyıl Teknik Seçmeli") bağlıdır |
| `Protokol`, `ProtokolDersi`, `ProtokolDipnotu` | Bölümler arası protokol, ders listesi ve dipnotlar | EEM → Bilgisayar ÇAP protokolü: 135 AKTS, 8 dipnot |
| `Ogrenci` | Kabul edilmiş öğrenci | Öğrenci no benzersiz; ya ÇAP ya YDP |
| `OgrenciDers` | Öğrencinin ders listesindeki bir satır | Protokolden oluşur; koordinatör gerekçeyle ekler/çıkarır; geçilmiş ders çıkarılamaz; seçmeli **yuvaya** gerçek ders atanır |
| `DersDenemesi` | Dersin bir dönemdeki bir alınışı | Her deneme ayrı; durum: planlandı, alındı, geçti, kaldı, muaf, çıkarıldı; onay: bekliyor → onaylandı (**kilitli**) / reddedildi; iptal edilir, silinmez |
| `NotGirisi` | Öğrencinin girdiği dönem sonu notu | Onaylı deneme kilitli olduğu için not ayrı kayıt olarak onay bekler; o dönemin not belgesi yüklenmeden gönderilemez |
| `DipnotMuafiyeti` | Protokol dipnotunun öğrenciye uygulanması | Onaylı "muaf" deneme oluşturur; gerekçeyle iptal edilir |
| `AnaDalGanoKaydi` | Ana dal GANO'su | Yalnızca koordinatör girer, **kaynağı** zorunlu |
| `Belge`, `BelgeIstegi` | Yüklenen belgeler, ek belge istekleri | Sürümlü (eski sürüm kalır); bekliyor / onaylandı / reddedildi; dosya web kökü dışında |
| `Mesaj` | Koordinatör ↔ öğrenci yazışması | Değiştirilemez, silinemez; ek dosya; okunmamış rozeti |
| `OzelNot` | Koordinatörün öğrenci kartına notu | Öğrenci görmez; değiştirilemez |
| `KuralAyari` | Yönerge eşikleri | **Sürümlü**: değişiklik yeni sürüm olur; her sürümde yönerge maddesi, dayanak, geçerlilik tarihi |
| `KuralUyarisi` | Kural kontrolünün ürettiği uyarı | Kullanılan kural değeri ve sürümü + ölçüm saklanır; değiştirilemez, yalnızca kapatılır |
| `IslemKaydi` | İşlem geçmişi | Kim, ne zaman, ne, eski değer, yeni değer, açıklama. **Uygulamada ve veritabanı tetikleyicisinde** değiştirilemez/silinemez |

## 4. Önemli tasarım kararları

### Onay akışı
```
Öğrenci girer ──> ONAY BEKLİYOR ──onayla──> ONAYLANDI (kilitli) ──düzelt (gerekçe)──> yeni değer + işlem kaydı
                        │                         └──iptal (gerekçe)──> İPTAL (kayıt kalır)
                        └──reddet (gerekçe)──> REDDEDİLDİ (kayıt kalır, öğrenci yeniden gönderebilir)
Koordinatör girer (geriye dönük dahil) ──> doğrudan ONAYLANDI
```
Hesaplara (AKTS, ortalama, kural kontrolü) **yalnızca onaylı** kayıtlar girer.

### Yönerge kuralları koda gömülmez
- Eşikler `KuralAyari` tablosunda durur ve koordinatör **Kural ayarları** ekranından günceller.
- Her değişiklik **yeni bir sürümdür**: yönerge maddesi ve değişikliğin dayanağı (ör. "Senato kararı 2026-20")
  zorunludur; eski sürüm silinmez, geçerlilik tarihiyle kalır.
- Uyarı, üretildiği andaki kural değerini ve sürümünü saklar. Kural değişince **eski uyarı yeniden yazılmaz**;
  kontrol yeni değerle tekrar çalışır, sonucu değişen uyarı kapatılır ve gerekiyorsa yeni sürüme dayanan yeni uyarı açılır.
- Kurallar yalnızca **uyarı** üretir; mezuniyet, sertifika ve kayıt silme kararını koordinatör gerekçeyle verir.

| Kural | Değer | Yönerge |
|---|---|---|
| ÇAP: ana dal GANO bir kez bu değere kadar düşebilir | 2.50 | ÇAP Md 9e |
| ÇAP: ikinci kez bu değerin altı → kayıt silme uyarısı | 2.72 | ÇAP Md 9e |
| ÇAP: mazeretsiz bu kadar dönem ders almama → uyarı | 2 | ÇAP Md 9d |
| ÇAP: mezuniyet için ana dal GANO | 2.72 | ÇAP Md 8c |
| ÇAP: azami süre | 7 yıl | ÇAP Md 8d |
| YDP: en az AKTS / ders | 30 AKTS / 6 ders | YDP Md 5g |
| YDP: bu kadar dönem ders almama → uyarı | 2 | YDP Md 7-4 |
| YDP: ana dal GANO altı → uyarı | 2.30 | YDP Md 7-5 |
| YDP: yandal GANO iki dönem altı → uyarı | 2.00 | YDP Md 7-6 |
| YDP: sertifika için yandal GANO | 2.00 | YDP Md 7-8 |
| Harf notu katsayıları (AA=4.00 … FF=0.00) | | Yönetmelik |

### Ders takibi
- Öğrencinin ders listesi kabulde **protokolden** oluşur. Seçmeli satırlar boş **yuvadır**: koordinatör gerekçeyle ders
  atar ya da öğrencinin seçmeli ders talebi kabul edilince ders boş yuvaya yerleşir.
- Protokol dipnotları (ör. "ana dalda Sinyal İşleme dersini alan öğrenci 5. yarıyıl seçmelisinden muaf") koordinatörce
  öğrenciye uygulanır; ilgili satır **muaf** olur.
- Her alınış ayrı **deneme**dir (kalınan dersin tekrarı ayrı satır olarak görünür). Tamamlanan / kalan ders ve AKTS özeti
  her ekranda gösterilir.
- **Form çıktıları:** FORM01 (ders kayıt formu, dönem bazında) ve kabul + ders protokol formu, A4 yazdırılabilir.
- **Geriye dönük giriş ve CSV:** Sistem açılmadan önceki öğrenciler ve dersleri koordinatörce tek tek ya da **CSV ile
  topluca** girilir. CSV önce önizlenir; bir satırda bile hata varsa hiçbir satır kaydedilmez.

### Belgeler ve mesajlaşma
- Belge sürümlüdür: aynı tür ve dönemde yeni sürüm eskisini silmez; önceki sürüm onay beklerken yenisi yüklenemez.
- Dönemin ÇAP/YDP not belgesi yüklenmeden (ya da reddedilmişse) not onaya gönderilemez.
- Dosya denetimi: içerikten tür tespiti, boyut, uzantı-içerik uyumu, PDF'te betik/gömülü dosya, resimde gizli veri.
- Yazışma kalıcıdır; mesaja dosya eklenebilir; yeni mesaj menüde rozetle bildirilir.

## 5. Yönerge yorumları ve hocaya bildirilen çelişkiler

Belgeler aslından okunarak (ÇAP Yönergesi 2026, YDP Yönergesi, ÇAP Rehberi Şubat 2025, protokol) şu noktalar tespit edildi:

1. **ÇAP Md 9e** — "bir defaya mahsus 2.50'nin altına düşebilir; ikinci kez 2.72'nin altına düşerse kaydı silinir"
   ifadesi iki türlü okunabiliyor. Uygulanan yorum: yarıyıl sonu GANO'su 2.72'nin altında kalan dönemler sayılır; ikinci
   kez olursa ya da ilk seferde 2.50'nin altına inerse **kritik** uyarı verilir. İki eşik de ayarlardan değiştirilebilir.
2. **Rehber eski madde numaralarını kullanıyor** (Şubat 2025; "Madde 4", "Madde 8"): 2026 yönergesinde aynı hükümler
   Madde 5 ve Madde 9. Sistemde 2026 yönergesinin numaraları kullanıldı.
3. **İki farklı mezuniyet ölçütü**: Rehber (yönetmelikten) "ÇAP program ortalaması en az 70/100, bir kez 65"; yönerge
   "ana dal GANO 2.72". 100'lük ortalamanın 4'lük sisteme dönüşümü tanımlı olmadığından bu kontrol otomatik yapılmıyor;
   program ortalaması ekranda gösteriliyor, karar koordinatörde.
4. Protokolün daha yeni bir sürümü olup olmadığı soruldu; sistemde tek protokol (EEM → Bilgisayar) yüklü.

Kontrol **edilmeyen** şartlar ve nedeni: ÇAP toplam 240 AKTS (ana dal dersleri sistemde tutulmuyor), YDP ek süre (ana dal
mezuniyet tarihi yok), mazeret ve kayıt dondurma (koordinatörün kararına bırakıldı).

## 6. Testler

`python manage.py test` → **244 otomatik test** (her değişiklikte çalışır; GitHub'da Docker imajı içinde de çalışır).

| Dosya | Ne doğrular |
|---|---|
| `test_servisler.py`, `test_onay.py` | Onay kilidi, gerekçe zorunluluğu, silme yasağı, işlem kaydının değiştirilemezliği (SQL dahil) |
| `test_yetki.py`, `test_ekranlar.py` | Her rol yalnızca kendi sayfalarını açar; öğrenci başkasının kaydını açamaz; başkan ve öğrenci POST'ları 403 ve veri değişmez |
| `test_koordinator_islemleri.py` | GANO, ders ekleme/çıkarma, düzeltme/iptal, kural sürümleri (madde ve dayanak zorunlu) |
| `test_kurallar.py` | Her yönerge kontrolü; yalnızca onaylı kayıt sayılır; kural değişince eski uyarı yeniden yazılmaz |
| `test_secmeli_dipnot.py` | Seçmeli yuva atama, dipnot muafiyeti, iptal |
| `test_ders_secimi.py`, `test_not_girisi.py` | Ders seçimi ve talepler; not belgesi şartı; not onayı |
| `test_belgeler.py`, `test_mesajlasma.py` | Dosya denetimi (zararlı içerik dahil), sürümler, yetkili indirme, mesajlaşma, ek belge isteği |
| `test_formlar.py`, `test_csv_aktarim.py` | FORM01 ve protokol formu; CSV önizleme, ya hep ya hiç, Türkçe Excel dosyası |
| `test_hata_sayfalari.py`, `test_ozel_not.py`, `test_seed_demo.py`, `hesaplar/tests.py` | Türkçe hata sayfaları, özel not gizliliği, demo verisi, şifre değiştirme |

Ek olarak: yerel **sızma testi** (44 kontrol), **bandit** statik analiz, **pip-audit** bağımlılık taraması,
`check --deploy` — ayrıntılar [`docs/guvenlik.md`](guvenlik.md). Birkaç kritik test, ilgili koruma geçici olarak
bozularak gerçekten hata yakaladığı doğrulandı.

**Temiz ortam testi:** `.github/workflows/docker.yml` her gönderimde GitHub'ın sıfırdan açtığı bir Linux makinesinde
Docker imajını oluşturur, imajın içinde testleri çalıştırır, uygulamayı başlatır ve sızma testini ona karşı çalıştırır.

## 7. Dağıtım

- **Canlı:** PythonAnywhere (HTTPS, `DEBUG=0`, gizli anahtar `.env`'de). Güncelleme adımları README'de; her güncellemeden
  önce veritabanı yedeklenir.
- **Docker:** `docker compose up --build` → http://localhost:8000. Veri `/veri` biriminde kalıcıdır; uygulama yetkisiz
  kullanıcıyla çalışır; sağlık kontrolü vardır.
