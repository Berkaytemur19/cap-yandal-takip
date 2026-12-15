"""Yerel sızma testi: uygulamaya dışarıdan, bir saldırgan gibi HTTP istekleri gönderir.

YALNIZCA kendi test ortamınızda çalıştırın. Betik localhost dışındaki adreslere istek göndermeyi reddeder.
Demo verisi yüklenmiş (seed_demo), DEBUG kapalı bir yerel sunucu bekler; veritabanının KOPYASI üzerinde
çalıştırın (testler mesaj, kilitlenme kaydı gibi veri bırakır). Kurulum adımları: docs/guvenlik.md.

    python guvenlik/sizma_testi.py http://127.0.0.1:8765

Yalnızca Python standart kütüphanesi kullanılır.
"""

import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

SIFRE = 'Demo.2026'
SONUCLAR = []


class Istemci:
    """Çerezleri kendisi taşıyan, yönlendirmeleri izlemeyen basit HTTP istemcisi.

    Canlı ayarlarda çerezler 'Secure' işaretlidir; yerel http testinde de gönderilebilsinler diye
    çerezler elle tutulur.
    """

    def __init__(self, taban):
        self.taban = taban.rstrip('/')
        self.cerezler = {}
        self.son_cerez_basliklari = []

    def istek(self, yol, veri=None, yontem=None, dosya=None, basliklar=None):
        url = self.taban + yol
        basliklar = dict(basliklar or {})
        basliklar['Referer'] = self.taban + '/'
        govde = None
        if dosya is not None:
            sinir = uuid.uuid4().hex
            parcalar = []
            for k, v in (veri or {}).items():
                parcalar.append(f'--{sinir}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
            alan, ad, icerik = dosya
            parcalar.append(f'--{sinir}\r\nContent-Disposition: form-data; name="{alan}"; filename="{ad}"\r\n'
                            f'Content-Type: application/octet-stream\r\n\r\n'.encode() + icerik + b'\r\n')
            parcalar.append(f'--{sinir}--\r\n'.encode())
            govde = b''.join(parcalar)
            basliklar['Content-Type'] = f'multipart/form-data; boundary={sinir}'
        elif veri is not None:
            govde = urllib.parse.urlencode(veri).encode()
            basliklar['Content-Type'] = 'application/x-www-form-urlencoded'
        if self.cerezler:
            basliklar['Cookie'] = '; '.join(f'{k}={v}' for k, v in self.cerezler.items())
        istek = urllib.request.Request(url, data=govde, headers=basliklar, method=yontem)
        acici = urllib.request.build_opener(_YonlendirmeYok)
        try:
            yanit = acici.open(istek, timeout=20)
            kod, icerik, baslik = yanit.status, yanit.read(), yanit.headers
        except urllib.error.HTTPError as hata:
            kod, icerik, baslik = hata.code, hata.read(), hata.headers
        self.son_cerez_basliklari = baslik.get_all('Set-Cookie') or []
        for satir in self.son_cerez_basliklari:
            ad, _, deger = satir.split(';', 1)[0].partition('=')
            if deger in ('', '""'):
                self.cerezler.pop(ad.strip(), None)
            else:
                self.cerezler[ad.strip()] = deger
        return kod, icerik.decode('utf-8', 'replace'), baslik

    def csrf(self, yol='/giris/'):
        _, html, _ = self.istek(yol)
        bulunan = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
        return bulunan.group(1) if bulunan else ''

    def giris(self, kullanici, sifre=SIFRE, sonraki=''):
        belirtec = self.csrf()
        veri = {'csrfmiddlewaretoken': belirtec, 'username': kullanici, 'password': sifre}
        if sonraki:
            veri['next'] = sonraki
        return self.istek('/giris/', veri)


class _YonlendirmeYok(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def kontrol(ad, kosul, ayrinti=''):
    SONUCLAR.append((ad, bool(kosul), ayrinti))
    print(f'  [{"GEÇTİ" if kosul else "KALDI"}] {ad}{" — " + ayrinti if ayrinti else ""}')


def sizinti_yok(html):
    return not any(iz in html for iz in ('Traceback', 'django.', 'SECRET_KEY', 'File "', 'DEBUG = True'))


def calistir(taban):
    sunucu = urllib.parse.urlparse(taban).hostname
    if sunucu not in ('127.0.0.1', 'localhost'):
        sys.exit('Bu betik yalnızca yerel test sunucusuna (127.0.0.1 / localhost) karşı çalıştırılabilir.')

    anonim = Istemci(taban)
    print('\n1) Oturum açmadan erişim')
    for yol in ['/', '/ogrenciler/', '/ogrenciler/1/', '/islem-gecmisi/', '/kurallar/', '/belgeler/1/dosya/',
                '/formlar/1/protokol/', '/csv-aktar/', '/benim/']:
        kod, _, b = anonim.istek(yol)
        kontrol(f'{yol} → giriş sayfasına yönlendirme', kod == 302 and '/giris/' in b.get('Location', ''), str(kod))

    print('\n2) Yetki aşımı (öğrenci başkasının verisine erişmeye çalışır)')
    elif_ = Istemci(taban)
    elif_.giris('24330101')
    _, benim, _ = elif_.istek('/benim/')
    kontrol('Öğrenci giriş yapabildi', 'Elif' in benim)
    for yol, aciklama in [('/ogrenciler/2/', 'başka öğrencinin kartı'), ('/formlar/2/protokol/', 'başkasının formu'),
                          ('/islem-gecmisi/', 'işlem geçmişi'), ('/kurallar/', 'kural ayarları'),
                          ('/onay-bekleyenler/', 'onay ekranı'), ('/csv-aktar/', 'CSV aktarım')]:
        kod, html, _ = elif_.istek(yol)
        kontrol(f'{aciklama} ({yol}) → 403', kod == 403, str(kod))
    kod, html, _ = elif_.istek('/ogrenciler/2/')
    kontrol('403 yanıtı Türkçe ve ayrıntısız', 'yetkiniz yok' in html and sizinti_yok(html))
    # Başka öğrencinin belgesi: koordinatörün görebildiği belgeler sırayla denenir (IDOR).
    kendi = Istemci(taban)
    kendi.giris('koordinator')
    _, elif_karti, _ = kendi.istek('/ogrenciler/1/')
    elifin = set(map(int, re.findall(r'/belgeler/(\d+)/dosya/', elif_karti)))
    var_olan = [pk for pk in range(1, 15) if kendi.istek(f'/belgeler/{pk}/dosya/')[0] == 200]
    baskasinin = [pk for pk in var_olan if pk not in elifin]
    erisilen = [pk for pk in baskasinin if elif_.istek(f'/belgeler/{pk}/dosya/')[0] == 200]
    kontrol('Başka öğrencinin belgesi numarasıyla indirilemez', baskasinin and not erisilen,
            f'denenen={baskasinin}, inen={erisilen}')
    belirtec = elif_.csrf('/benim/')
    kod, _, _ = elif_.istek('/denemeler/1/onayla/', {'csrfmiddlewaretoken': belirtec})
    kontrol('Öğrenci geçerli CSRF belirteciyle bile onay yapamaz → 403', kod == 403, str(kod))

    print('\n3) Bölüm başkanı yalnızca izler')
    baskan = Istemci(taban)
    baskan.giris('baskan')
    belirtec = baskan.csrf('/ogrenciler/')
    for yol, veri in [('/ogrenciler/1/karar/', {'kayit_durumu': 'KAYDI_SILINDI', 'gerekce': 'deneme'}),
                      ('/kurallar/cap.mezuniyet_gano/', {'cap.mezuniyet_gano-deger': '1', 'cap.mezuniyet_gano-madde': 'x',
                                                         'cap.mezuniyet_gano-dayanak': 'x'}),
                      ('/ogrenciler/1/gano/', {'yil': '2025', 'donem_turu': 'GUZ', 'gano': '1', 'kaynak': 'x'})]:
        kod, _, _ = baskan.istek(yol, {'csrfmiddlewaretoken': belirtec, **veri})
        kontrol(f'Başkan POST {yol} → 403', kod == 403, str(kod))

    print('\n4) CSRF, oturum ve yönlendirme')
    kod, html, _ = kendi.istek('/ogrenciler/1/ozel-not/', {'metin': 'CSRF belirteci olmadan'})
    kontrol('CSRF belirteci olmayan POST → 403', kod == 403, str(kod))
    kontrol('CSRF hatası Türkçe ve ayrıntısız', 'güvenlik doğrulamasından' in html and sizinti_yok(html))
    kod, _, _ = kendi.istek('/cikis/')
    kontrol('Çıkış GET ile yapılamaz (yalnızca POST) → 405', kod == 405, str(kod))
    yeni = Istemci(taban)
    kod, _, b = yeni.giris('25330102', sonraki='https://kotu-site.example/')
    kontrol('Girişten sonra dış siteye yönlendirme yok (open redirect)',
            kod == 302 and 'kotu-site' not in b.get('Location', ''), b.get('Location', ''))
    oturum_cerezi = next((c for c in yeni.son_cerez_basliklari if c.startswith('sessionid=')), '')
    kontrol('Oturum çerezi HttpOnly', 'httponly' in oturum_cerezi.lower(), oturum_cerezi.split(';', 1)[-1].strip())
    kontrol('Oturum çerezi Secure (yalnızca HTTPS)', 'secure' in oturum_cerezi.lower())

    print('\n5) Hata iletileri ve güvenlik başlıkları')
    kod, html, b = anonim.istek('/olmayan/../../etc/passwd')
    kontrol('Olmayan sayfa → Türkçe 404, ayrıntı yok', kod == 404 and 'bulunamadı' in html and sizinti_yok(html), str(kod))
    kod, html, _ = kendi.istek('/belgeler/..%2f..%2fconfig%2fsettings.py/dosya/')
    kontrol('Dosya yolu geçişi (path traversal) → 404', kod == 404, str(kod))
    _, _, b = anonim.istek('/giris/')
    kontrol('X-Frame-Options: DENY (tıklama hırsızlığına karşı)', b.get('X-Frame-Options') == 'DENY', str(b.get('X-Frame-Options')))
    kontrol('X-Content-Type-Options: nosniff', b.get('X-Content-Type-Options') == 'nosniff')
    kontrol('Referrer-Policy: same-origin', b.get('Referrer-Policy') == 'same-origin')
    kontrol('Sunucu sürüm bilgisi yok', 'Django' not in (b.get('Server') or '') and not b.get('X-Powered-By'),
            str(b.get('Server')))

    print('\n6) Girdi saldırıları')
    kod, html, _ = kendi.istek('/ogrenciler/?q=' + urllib.parse.quote("' OR '1'='1' --"))
    kontrol('SQL enjeksiyonu denemesi → hata yok, kayıt sızmaz', kod == 200 and sizinti_yok(html)
            and 'Elif' not in html, str(kod))
    zeynep = Istemci(taban)
    zeynep.giris('25330201')
    belirtec = zeynep.csrf('/benim/mesajlar/')
    zeynep.istek('/benim/mesajlar/', {'csrfmiddlewaretoken': belirtec, 'metin': '<script>alert("xss")</script>'})
    _, mesajlar, _ = kendi.istek('/mesajlar/3/')
    kontrol('XSS: mesajdaki betik kaçışlanır (çalışmaz)', '<script>alert("xss")' not in mesajlar
            and '&lt;script&gt;' in mesajlar)
    belirtec = zeynep.csrf('/benim/belgeler/')
    pdf = (b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog /OpenAction << /S /JavaScript /JS (app.alert(1)) >> >>\nendobj\n'
           b'trailer\n<< /Root 1 0 R >>\n%%EOF\n')
    for ad, icerik, aciklama in [('form.pdf', pdf, 'JavaScript içeren PDF'),
                                 ('form.pdf', b'MZ\x90\x00' + b'\x00' * 200, 'uzantısı .pdf yapılmış program (exe)'),
                                 ('form.php', b'<?php system($_GET["k"]); ?>', 'PHP betiği')]:
        kod, html, _ = zeynep.istek('/benim/belgeler/', {'csrfmiddlewaretoken': belirtec, 'tur': 'DIGER'},
                                    dosya=('dosya', ad, icerik))
        kontrol(f'Zararlı yükleme reddedilir: {aciklama}', kod in (200, 400) and ('kabul edilmedi' in html
                or 'Yalnızca PDF' in html or 'uyuşmuyor' in html), str(kod))

    print('\n7) Şifre politikası ve kaba kuvvet')
    # Emre'nin hesabı DJANGO_KORUNAN_HESAPLAR listesinde olmamalı (korunan hesapta şifre formu tamamen kapalıdır).
    emre = Istemci(taban)
    emre.giris('26330202')
    for zayif, aciklama in [('12345678', 'yalnızca rakam'), ('password', 'çok yaygın'), ('abc', 'çok kısa'),
                            ('26330202a', 'kullanıcı adına benzer')]:
        belirtec = emre.csrf('/sifre/')
        kod, html, _ = emre.istek('/sifre/', {'csrfmiddlewaretoken': belirtec, 'old_password': SIFRE,
                                              'new_password1': zayif, 'new_password2': zayif})
        # Başarılı değişiklik 302 ile yönlendirir; reddedilince form, Django'nun parola uyarısıyla yeniden gelir.
        # Django'nun şifre denetleyicisi iletileri: "Bu parola çok kısa/geneldir/tamamıyla sayısaldır", "Parolanız ... çok benzerdir".
        reddedildi = re.search(r'Bu parola|Parolanız', html) is not None
        kontrol(f'Zayıf şifre reddedilir ({aciklama})', kod == 200 and reddedildi, str(kod))
    saldirgan = Istemci(taban)
    for _ in range(5):
        saldirgan.giris('baskan', 'yanlis-sifre')
    kod, html, _ = saldirgan.giris('baskan', SIFRE)
    kontrol('5 hatalı denemeden sonra doğru şifre de kabul edilmez (hesap kilidi)',
            kod in (403, 429) or 'kilitlendi' in html, str(kod))

    gecen = sum(1 for _, g, _ in SONUCLAR if g)
    print(f'\nSonuç: {gecen}/{len(SONUCLAR)} kontrol geçti.')
    return gecen == len(SONUCLAR)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(0 if calistir(sys.argv[1]) else 1)
