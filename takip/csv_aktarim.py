"""CSV ile toplu aktarım: mevcut öğrenciler ve geçmiş (geriye dönük) ders kayıtları.

- Her satır elle girişteki servis fonksiyonundan geçer (öğrenci ekleme, geriye dönük deneme); aynı iş kuralları
  uygulanır ve her satır işlem geçmişine yazılır.
- Önce önizleme yapılır: aktarım bir veritabanı işleminde (transaction) denenir ve geri alınır. Koordinatör
  onaylayınca aynı işlem kalıcı yapılır.
- Ya hep ya hiç: bir satırda bile hata varsa hiçbir satır kaydedilmez.
- Excel'in Türkçe kaydettiği dosyalar (Windows-1254, ';' ayırıcı) ve UTF-8 dosyalar okunur.
"""

import csv
import io
from dataclasses import dataclass, field

from django.core.exceptions import PermissionDenied
from django.db import transaction

from . import services
from .models import DenemeDurumu, DersTuru, DonemTuru, HarfNotu, Ogrenci, ProgramTuru, Protokol

AZAMI_BOYUT = 512 * 1024
AZAMI_SATIR = 2000

TURLER = {
    'ogrenci': {
        'ad': 'Öğrenci listesi',
        'sutunlar': ['ogrenci_no', 'ad', 'soyad', 'okul_eposta', 'program', 'ana_dal_bolumu', 'protokol',
                     'kabul_yili', 'kabul_donemi'],
        'ornek': [['26330103', 'Ayşe', 'Demir', '26330103@ogr.example.edu.tr', 'CAP', 'Elektrik-Elektronik Müh.',
                   'EEM → Bilgisayar Müh. ÇAP', '2026', 'GUZ']],
    },
    'ders': {
        'ad': 'Geçmiş ders kayıtları (geriye dönük)',
        'sutunlar': ['ogrenci_no', 'ders_kodu', 'yil', 'donem', 'durum', 'harf_notu'],
        'ornek': [['26330103', '3301156', '2026', 'GUZ', 'GECTI', 'BB'],
                  ['26330103', '3301351', '2026', 'GUZ', 'KALDI', 'FF']],
    },
}

# Kullanıcının yazabileceği farklı biçimler → sistemdeki kod.
PROGRAMLAR = {'CAP': ProgramTuru.CAP, 'ÇAP': ProgramTuru.CAP, 'YDP': ProgramTuru.YDP, 'YANDAL': ProgramTuru.YDP}
DONEMLER = {'GUZ': DonemTuru.GUZ, 'GÜZ': DonemTuru.GUZ, 'BAHAR': DonemTuru.BAHAR, 'YAZ': DonemTuru.YAZ}
DURUMLAR = {
    'GECTI': DenemeDurumu.GECTI, 'GEÇTİ': DenemeDurumu.GECTI, 'KALDI': DenemeDurumu.KALDI,
    'MUAF': DenemeDurumu.MUAF, 'ALINDI': DenemeDurumu.ALINDI, 'ALINDİ': DenemeDurumu.ALINDI,
    'PLANLANDI': DenemeDurumu.PLANLANDI,
}


class CsvHatasi(Exception):
    """Dosyanın bütünüyle okunamadığı durum (kodlama, başlık, boyut)."""


@dataclass
class Sonuc:
    satirlar: list = field(default_factory=list)   # [(satır no, 'tamam' | 'hata', mesaj)]
    sifreler: list = field(default_factory=list)   # [(öğrenci no, ad soyad, geçici şifre)] — yalnızca uygulanınca
    uygulandi: bool = False

    @property
    def hata_sayisi(self):
        return sum(1 for _, durum, _ in self.satirlar if durum == 'hata')

    @property
    def basarili_sayisi(self):
        return sum(1 for _, durum, _ in self.satirlar if durum == 'tamam')


def _buyuk(metin):
    return (metin or '').strip().replace('i', 'İ').replace('ı', 'I').upper()


def oku(icerik, tur):
    """Baytları satır sözlüklerine çevirir: [(satır no, {sütun: değer}), ...]."""
    if len(icerik) > AZAMI_BOYUT:
        raise CsvHatasi(f'Dosya en fazla {AZAMI_BOYUT // 1024} KB olabilir.')
    for kodlama in ('utf-8-sig', 'cp1254'):
        try:
            metin = icerik.decode(kodlama)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise CsvHatasi('Dosya okunamadı: UTF-8 veya Türkçe Windows (1254) kodlamasıyla kaydedin.')
    if not metin.strip():
        raise CsvHatasi('Dosya boş.')
    ilk_satir = metin.splitlines()[0]
    ayirici = max([';', ',', '\t'], key=ilk_satir.count)
    okuyucu = csv.reader(io.StringIO(metin), delimiter=ayirici)
    basliklar = [b.strip().lower() for b in next(okuyucu)]
    beklenen = TURLER[tur]['sutunlar']
    eksik = [s for s in beklenen if s not in basliklar]
    if eksik:
        raise CsvHatasi(f'Başlık satırında şu sütunlar eksik: {", ".join(eksik)}. '
                        f'Beklenen sütunlar: {", ".join(beklenen)}.')
    satirlar = []
    for no, satir in enumerate(okuyucu, start=2):
        if not any(h.strip() for h in satir):
            continue
        satirlar.append((no, {b: (satir[i].strip() if i < len(satir) else '') for i, b in enumerate(basliklar)}))
    if not satirlar:
        raise CsvHatasi('Dosyada başlık satırından başka satır yok.')
    if len(satirlar) > AZAMI_SATIR:
        raise CsvHatasi(f'Bir dosyada en fazla {AZAMI_SATIR} satır aktarılabilir.')
    return satirlar


def _zorunlu(veri, *sutunlar):
    bos = [s for s in sutunlar if not veri.get(s)]
    if bos:
        raise services.IslemHatasi(f'boş sütun: {", ".join(bos)}')


def _sec(sozluk, deger, ad):
    kod = sozluk.get(_buyuk(deger))
    if kod is None:
        raise services.IslemHatasi(f'{ad} geçersiz: "{deger}" (geçerli değerler: {", ".join(sorted(set(sozluk)))})')
    return kod


def _yil(deger):
    try:
        yil = int(deger)
    except (TypeError, ValueError):
        raise services.IslemHatasi(f'yıl sayı olmalı: "{deger}"')
    if not 2000 <= yil <= 2100:
        raise services.IslemHatasi(f'yıl 2000-2100 arasında olmalı: "{deger}"')
    return yil


def _ogrenci_satiri(kullanici, veri, sonuc):
    _zorunlu(veri, *TURLER['ogrenci']['sutunlar'])
    program = _sec(PROGRAMLAR, veri['program'], 'program')
    protokol = Protokol.objects.filter(ad=veri['protokol'], aktif=True).first()
    if protokol is None:
        raise services.IslemHatasi(f'protokol bulunamadı: "{veri["protokol"]}" (adı ders kataloğundaki gibi yazın)')
    donem = services.donem_bul_veya_ekle(kullanici, _yil(veri['kabul_yili']),
                                         _sec(DONEMLER, veri['kabul_donemi'], 'kabul dönemi'))
    ogrenci, sifre = services.ogrenci_ekle(
        kullanici, ogrenci_no=veri['ogrenci_no'], ad=veri['ad'], soyad=veri['soyad'],
        okul_eposta=veri['okul_eposta'], program_turu=program, ana_dal_bolumu=veri['ana_dal_bolumu'],
        protokol=protokol, kabul_donemi=donem,
    )
    sonuc.sifreler.append((ogrenci.ogrenci_no, ogrenci.ad_soyad, sifre))
    return f'{ogrenci.ogrenci_no} {ogrenci.ad_soyad} eklendi ({ogrenci.ders_listesi.count()} ders protokolden)'


def _ders_satiri(kullanici, veri, sonuc):
    _zorunlu(veri, 'ogrenci_no', 'ders_kodu', 'yil', 'donem', 'durum')
    ogrenci = Ogrenci.objects.filter(ogrenci_no=veri['ogrenci_no']).first()
    if ogrenci is None:
        raise services.IslemHatasi(f'öğrenci bulunamadı: {veri["ogrenci_no"]}')
    kod = veri['ders_kodu']
    listede = ogrenci.ders_listesi.filter(listede=True).select_related('ders')
    kalem = listede.filter(ders__kod=kod).first() or listede.filter(secilen_ders__kod=kod).first()
    if kalem is None:
        # Seçmeli ders ise öğrencinin o havuzdaki boş yuvasına yerleştirilir.
        ders = services.Ders.objects.filter(kod=kod, tur=DersTuru.SECMELI).first()
        yuva = ders and listede.filter(ders_id=ders.havuz_id, secilen_ders__isnull=True).order_by('pk').first()
        if not yuva:
            raise services.IslemHatasi(f'{kod} öğrencinin ders listesinde yok')
        kalem = services.secmeli_ata(kullanici, yuva, ders, 'CSV ile geriye dönük aktarım')
    donem = services.donem_bul_veya_ekle(kullanici, _yil(veri['yil']), _sec(DONEMLER, veri['donem'], 'dönem'))
    durum = _sec(DURUMLAR, veri['durum'], 'durum')
    harf = _buyuk(veri.get('harf_notu'))
    if harf and harf not in HarfNotu.values:
        raise services.IslemHatasi(f'harf notu geçersiz: "{veri["harf_notu"]}"')
    services.deneme_ekle(kullanici, kalem, donem, durum, harf, geriye_donuk=True)
    return f'{ogrenci.ogrenci_no} · {kalem.gorunen_ders.kod} · {donem} · {DenemeDurumu(durum).label} {harf}'.strip()


ISLEYICILER = {'ogrenci': _ogrenci_satiri, 'ders': _ders_satiri}


class _GeriAl(Exception):
    pass


def aktar(kullanici, tur, satirlar, uygula=False, dosya_adi=''):
    """Satırları aktarır. uygula=False ise (önizleme) veya herhangi bir satır hatalıysa hiçbir şey kaydedilmez."""
    services._koordinator_olmali(kullanici)
    if tur not in ISLEYICILER:
        raise PermissionDenied
    sonuc = Sonuc()
    try:
        with transaction.atomic(), services.kontroller_ertelenmis():
            for no, veri in satirlar:
                try:
                    with transaction.atomic():
                        mesaj = ISLEYICILER[tur](kullanici, veri, sonuc)
                except services.IslemHatasi as hata:
                    sonuc.satirlar.append((no, 'hata', str(hata)))
                else:
                    sonuc.satirlar.append((no, 'tamam', mesaj))
            if sonuc.hata_sayisi or not uygula:
                raise _GeriAl
            services.islem_kaydet(
                kullanici, 'csv_aktarim', kullanici,
                yeni={'tur': TURLER[tur]['ad'], 'dosya': dosya_adi, 'eklenen': str(sonuc.basarili_sayisi)},
            )
    except _GeriAl:
        sonuc.sifreler = []
        return sonuc
    sonuc.uygulandi = True
    return sonuc


def ornek_dosya(tur):
    """Excel'de doğru açılsın diye UTF-8 BOM'lu, ';' ayırıcılı örnek CSV."""
    cikti = io.StringIO()
    yazici = csv.writer(cikti, delimiter=';')
    yazici.writerow(TURLER[tur]['sutunlar'])
    yazici.writerows(TURLER[tur]['ornek'])
    return '﻿' + cikti.getvalue()
