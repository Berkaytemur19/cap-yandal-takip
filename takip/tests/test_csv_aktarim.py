"""CSV ile toplu aktarım: önizleme, ya hep ya hiç, Türkçe Excel dosyası, yetki."""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from takip import csv_aktarim
from takip.models import DenemeDurumu, IslemKaydi, Ogrenci

from .yardimci import TestVerisi

OGRENCI_BASLIK = 'ogrenci_no;ad;soyad;okul_eposta;program;ana_dal_bolumu;protokol;kabul_yili;kabul_donemi\n'


def ogrenci_csv(*satirlar, kodlama='utf-8'):
    return (OGRENCI_BASLIK + ''.join(s + '\n' for s in satirlar)).encode(kodlama)


IYI_1 = '3001;Çağla;Işık;3001@ogr.example.edu.tr;CAP;EEM;Test ÇAP;2024;GUZ'
IYI_2 = '3002;Şükrü;Öztürk;3002@ogr.example.edu.tr;ÇAP;EEM;Test ÇAP;2024;Bahar'
HATALI = '3003;Ali;Veli;3003@ogr.example.edu.tr;XYZ;EEM;Test ÇAP;2024;GUZ'


class CsvServisTest(TestVerisi, TestCase):
    def test_onizleme_hicbir_sey_kaydetmez(self):
        satirlar = csv_aktarim.oku(ogrenci_csv(IYI_1, IYI_2), 'ogrenci')
        sonuc = csv_aktarim.aktar(self.koordinator, 'ogrenci', satirlar, uygula=False)
        self.assertEqual((sonuc.basarili_sayisi, sonuc.hata_sayisi, sonuc.uygulandi), (2, 0, False))
        self.assertFalse(Ogrenci.objects.filter(ogrenci_no__in=['3001', '3002']).exists())
        self.assertFalse(IslemKaydi.objects.filter(islem='csv_aktarim').exists())

    def test_uygulayinca_ogrenciler_ve_hesaplari_acilir(self):
        satirlar = csv_aktarim.oku(ogrenci_csv(IYI_1, IYI_2), 'ogrenci')
        sonuc = csv_aktarim.aktar(self.koordinator, 'ogrenci', satirlar, uygula=True, dosya_adi='liste.csv')
        self.assertTrue(sonuc.uygulandi)
        cagla = Ogrenci.objects.get(ogrenci_no='3001')
        self.assertEqual((cagla.ad, cagla.soyad, cagla.ders_listesi.count()), ('Çağla', 'Işık', 2))
        self.assertEqual(Ogrenci.objects.get(ogrenci_no='3002').kabul_donemi.donem, 'BAHAR')
        self.assertEqual(len(sonuc.sifreler), 2)
        self.assertTrue(IslemKaydi.objects.filter(islem='ogrenci_ekle', nesne_metni__contains='3001').exists())
        self.assertTrue(IslemKaydi.objects.filter(islem='csv_aktarim').exists())

    def test_bir_satir_hataliysa_hicbiri_kaydedilmez(self):
        satirlar = csv_aktarim.oku(ogrenci_csv(IYI_1, HATALI, IYI_2), 'ogrenci')
        sonuc = csv_aktarim.aktar(self.koordinator, 'ogrenci', satirlar, uygula=True)
        self.assertFalse(sonuc.uygulandi)
        self.assertEqual(sonuc.hata_sayisi, 1)
        hata = [s for s in sonuc.satirlar if s[1] == 'hata'][0]
        self.assertEqual(hata[0], 3)  # dosyadaki satır numarası
        self.assertIn('program geçersiz', hata[2])
        self.assertFalse(Ogrenci.objects.filter(ogrenci_no__in=['3001', '3002', '3003']).exists())
        self.assertEqual(sonuc.sifreler, [])

    def test_ayni_ogrenci_iki_kez_eklenemez(self):
        satirlar = csv_aktarim.oku(ogrenci_csv('1001;X;Y;yeni@ogr.example.edu.tr;CAP;EEM;Test ÇAP;2024;GUZ'), 'ogrenci')
        sonuc = csv_aktarim.aktar(self.koordinator, 'ogrenci', satirlar, uygula=True)
        self.assertIn('zaten kayıtlı', sonuc.satirlar[0][2])

    def test_turkce_excel_dosyasi_okunur(self):
        satirlar = csv_aktarim.oku(ogrenci_csv(IYI_1, kodlama='cp1254'), 'ogrenci')
        self.assertEqual(satirlar[0][1]['ad'], 'Çağla')
        virgullu = OGRENCI_BASLIK.replace(';', ',') + IYI_1.replace(';', ',') + '\n'
        self.assertEqual(csv_aktarim.oku(('﻿' + virgullu).encode('utf-8'), 'ogrenci')[0][1]['soyad'], 'Işık')

    def test_eksik_baslik_anlasilir_hata_verir(self):
        with self.assertRaisesMessage(csv_aktarim.CsvHatasi, 'eksik: protokol'):
            csv_aktarim.oku(b'ogrenci_no;ad;soyad;okul_eposta;program;ana_dal_bolumu;kabul_yili;kabul_donemi\n1;a;b;c;d;e;f;g\n',
                            'ogrenci')

    def test_gecmis_ders_kayitlari_geriye_donuk_onayli_girilir(self):
        csv = ('ogrenci_no;ders_kodu;yil;donem;durum;harf_notu\n'
               '1001;3301156;2025;GUZ;GECTI;BA\n'
               '1001;3301354;2025;BAHAR;Kaldı;ff\n').encode()
        sonuc = csv_aktarim.aktar(self.koordinator, 'ders', csv_aktarim.oku(csv, 'ders'), uygula=True)
        self.assertTrue(sonuc.uygulandi, sonuc.satirlar)
        deneme = self.ogrenci_a.ders_listesi.get(ders=self.ders2).denemeler.get()
        self.assertEqual((deneme.durum, deneme.harf_notu, deneme.geriye_donuk, deneme.onay_durumu),
                         (DenemeDurumu.KALDI, 'FF', True, 'ONAYLANDI'))

    def test_listede_olmayan_ders_hata(self):
        csv = 'ogrenci_no;ders_kodu;yil;donem;durum;harf_notu\n1001;9999999;2025;GUZ;GECTI;BA\n'.encode()
        sonuc = csv_aktarim.aktar(self.koordinator, 'ders', csv_aktarim.oku(csv, 'ders'), uygula=True)
        self.assertFalse(sonuc.uygulandi)
        self.assertIn('listesinde yok', sonuc.satirlar[0][2])


class CsvEkranTest(TestVerisi, TestCase):
    def yukle(self, icerik, tur='ogrenci'):
        return self.client.post(reverse('csv_aktar'), {
            'islem': 'onizle', 'tur': tur, 'dosya': SimpleUploadedFile('liste.csv', icerik, 'text/csv')})

    def test_onizle_sonra_aktar(self):
        self.client.force_login(self.koordinator)
        cevap = self.yukle(ogrenci_csv(IYI_1))
        self.assertContains(cevap, 'Önizleme')
        self.assertContains(cevap, '1 satırı aktar')
        self.assertFalse(Ogrenci.objects.filter(ogrenci_no='3001').exists())
        cevap = self.client.post(reverse('csv_aktar'), {'islem': 'uygula'})
        self.assertContains(cevap, 'Aktarım tamamlandı')
        self.assertContains(cevap, 'Geçici şifreler yalnızca şimdi gösterilir')
        self.assertTrue(Ogrenci.objects.filter(ogrenci_no='3001').exists())
        # Aynı onay ikinci kez gönderilirse tekrar aktarılmaz.
        self.client.post(reverse('csv_aktar'), {'islem': 'uygula'})
        self.assertEqual(Ogrenci.objects.filter(ogrenci_no='3001').count(), 1)

    def test_hatali_dosyada_aktar_dugmesi_yok(self):
        self.client.force_login(self.koordinator)
        cevap = self.yukle(ogrenci_csv(HATALI))
        self.assertContains(cevap, '1 satır hatalı')
        self.assertNotContains(cevap, 'satırı aktar')

    def test_ornek_dosya_iner(self):
        self.client.force_login(self.koordinator)
        cevap = self.client.get(reverse('csv_ornek', args=['ders']))
        self.assertEqual(cevap['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('ogrenci_no;ders_kodu', cevap.content.decode('utf-8-sig'))

    def test_baskan_ve_ogrenci_kullanamaz(self):
        for kullanici in (self.baskan, self.ogrenci_a.kullanici):
            self.client.force_login(kullanici)
            self.assertEqual(self.client.get(reverse('csv_aktar')).status_code, 403)
            self.assertEqual(self.yukle(ogrenci_csv(IYI_1)).status_code, 403)
        self.assertFalse(Ogrenci.objects.filter(ogrenci_no='3001').exists())
