"""Seçmeli yuvaları (havuzdan gerçek ders atama) ve protokol dipnot muafiyetleri."""

from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse

from hesaplar.models import Kullanici, Rol
from takip import services
from takip.models import (
    DenemeDurumu, DersTuru, DipnotMuafiyeti, DonemTuru, IslemKaydi, OnayDurumu, ProgramTuru,
)


class SecmeliDipnotVerisi:
    @classmethod
    def setUpTestData(cls):
        k = cls.koordinator = Kullanici.objects.create_user('koord', password='Test.12345', rol=Rol.KOORDINATOR)
        cls.baskan = Kullanici.objects.create_user('baskan', password='Test.12345', rol=Rol.BOLUM_BASKANI)
        cls.donem = services.donem_bul_veya_ekle(k, 2025, DonemTuru.GUZ)
        cls.zorunlu = services.katalog_dersi_ekle(k, '3301651', 'Yapay Zeka', 4, DersTuru.ZORUNLU)
        cls.ts5 = services.katalog_dersi_ekle(k, 'TS5', '5. Yarıyıl Teknik Seçmeli', 4, DersTuru.SECMELI_HAVUZ)
        cls.ts6 = services.katalog_dersi_ekle(k, 'TS6', '6. Yarıyıl Teknik Seçmeli', 4, DersTuru.SECMELI_HAVUZ)
        cls.sinyal = services.katalog_dersi_ekle(k, '3301561', 'Sinyal İşleme', 4, DersTuru.SECMELI, cls.ts5)
        cls.madencilik = services.katalog_dersi_ekle(k, '3301568', 'Veri Madenciliği', 4, DersTuru.SECMELI, cls.ts5)
        cls.robotik = services.katalog_dersi_ekle(k, '3301665', 'Robotik', 4, DersTuru.SECMELI, cls.ts6)
        cls.protokol = services.protokol_ekle(
            k, 'Test ÇAP', ProgramTuru.CAP, 'EEM', [(cls.zorunlu, 6), (cls.ts5, 5), (cls.ts5, 5)])
        cls.dipnot_zorunlu = services.protokol_dipnotu_ekle(
            k, cls.protokol, 4, '3302561', 'Makine Öğrenmesi ve Yapay Zekâ', cls.zorunlu, 'metin 4')
        cls.dipnot_secmeli = services.protokol_dipnotu_ekle(
            k, cls.protokol, 2, '3302758', 'Sayısal Sinyal İşleme', cls.sinyal, 'metin 2')
        cls.ogrenci, _ = services.ogrenci_ekle(
            k, ogrenci_no='1001', ad='Ayşe', soyad='Test', okul_eposta='1001@ogr.example.edu.tr',
            program_turu=ProgramTuru.CAP, ana_dal_bolumu='EEM', protokol=cls.protokol,
            kabul_donemi=cls.donem, sifre='Test.12345',
        )

    def yuvalar(self):
        return list(self.ogrenci.ders_listesi.filter(ders=self.ts5).order_by('pk'))


class SecmeliYuvaTest(SecmeliDipnotVerisi, TestCase):
    def test_havuzdan_ders_atanir_ve_kaydedilir(self):
        yuva = self.yuvalar()[0]
        services.secmeli_ata(self.koordinator, yuva, self.madencilik, 'Öğrenciyle planlandı')
        yuva.refresh_from_db()
        self.assertEqual(yuva.secilen_ders, self.madencilik)
        self.assertEqual(yuva.gorunen_ders, self.madencilik)
        kayit = IslemKaydi.objects.get(islem='secmeli_ata')
        self.assertEqual(kayit.yeni_deger, {'secilen_ders': '3301568'})

    def test_baska_havuzun_dersi_atanamaz(self):
        with self.assertRaises(services.IslemHatasi):
            services.secmeli_ata(self.koordinator, self.yuvalar()[0], self.robotik, 'x')

    def test_ayni_ders_iki_yuvaya_atanamaz(self):
        bir, iki = self.yuvalar()
        services.secmeli_ata(self.koordinator, bir, self.sinyal, 'x')
        with self.assertRaises(services.IslemHatasi):
            services.secmeli_ata(self.koordinator, iki, self.sinyal, 'x')

    def test_gerekcesiz_atama_yapilmaz(self):
        with self.assertRaises(services.IslemHatasi):
            services.secmeli_ata(self.koordinator, self.yuvalar()[0], self.sinyal, '  ')

    def test_bos_yuvaya_kayit_girilemez(self):
        with self.assertRaises(services.IslemHatasi):
            services.deneme_ekle(self.koordinator, self.yuvalar()[0], self.donem, DenemeDurumu.ALINDI)

    def test_kaydi_olan_yuvanin_dersi_degistirilemez(self):
        yuva = self.yuvalar()[0]
        services.secmeli_ata(self.koordinator, yuva, self.sinyal, 'x')
        deneme = services.deneme_ekle(self.koordinator, yuva, self.donem, DenemeDurumu.GECTI, 'BB')
        with self.assertRaises(services.IslemHatasi):
            services.secmeli_ata(self.koordinator, yuva, self.madencilik, 'değiştir')
        # Kayıt gerekçeyle iptal edilince değiştirilebilir (geçmiş silinmez, işlem kaydında kalır).
        services.deneme_iptal(self.koordinator, deneme, 'Yanlış ders girilmiş')
        services.secmeli_ata(self.koordinator, yuva, self.madencilik, 'değiştir')
        yuva.refresh_from_db()
        self.assertEqual(yuva.secilen_ders, self.madencilik)

    def test_yalnizca_koordinator_atar(self):
        with self.assertRaises(PermissionDenied):
            services.secmeli_ata(self.baskan, self.yuvalar()[0], self.sinyal, 'x')
        with self.assertRaises(PermissionDenied):
            services.secmeli_ata(self.ogrenci.kullanici, self.yuvalar()[0], self.sinyal, 'x')

    def test_secmeli_talebi_kabul_edilince_yuvaya_yerlesir(self):
        talep = services.talep_gonder(self.ogrenci.kullanici, 'Sinyal işleme almak istiyorum', ders=self.sinyal)
        services.talep_kabul(self.koordinator, talep, self.sinyal)
        self.assertEqual(self.yuvalar()[0].secilen_ders, self.sinyal)
        self.assertEqual(self.ogrenci.ders_listesi.count(), 3)  # yeni satır açılmadı

    def test_ogrenci_bos_yuvayi_secemez_atanmisi_secer(self):
        bir, iki = self.yuvalar()
        services.secmeli_ata(self.koordinator, bir, self.sinyal, 'x')
        self.client.force_login(self.ogrenci.kullanici)
        cevap = self.client.get(reverse('ders_sec'))
        secenekler = list(cevap.context['secim_formu'].fields['kalemler'].queryset)
        self.assertIn(bir, secenekler)
        self.assertNotIn(iki, secenekler)
        self.assertContains(cevap, 'Sinyal İşleme')

    def test_ekran_baskan_atayamaz(self):
        yuva = self.yuvalar()[0]
        self.client.force_login(self.baskan)
        cevap = self.client.post(reverse('secmeli_ata', args=[yuva.pk]), {'ders': self.sinyal.pk, 'gerekce': 'x'})
        self.assertEqual(cevap.status_code, 403)
        yuva.refresh_from_db()
        self.assertIsNone(yuva.secilen_ders)

    def test_ekran_koordinator_atar(self):
        yuva = self.yuvalar()[0]
        self.client.force_login(self.koordinator)
        cevap = self.client.post(reverse('secmeli_ata', args=[yuva.pk]),
                                 {'ders': self.sinyal.pk, 'gerekce': 'Planlandı'}, follow=True)
        self.assertContains(cevap, 'Atanan ders')
        yuva.refresh_from_db()
        self.assertEqual(yuva.secilen_ders, self.sinyal)

    def test_katalogda_secmeli_ders_havuzsuz_eklenemez(self):
        with self.assertRaises(services.IslemHatasi):
            services.katalog_dersi_ekle(self.koordinator, '3301999', 'X', 4, DersTuru.SECMELI)
        with self.assertRaises(services.IslemHatasi):
            services.katalog_dersi_ekle(self.koordinator, '3301998', 'Y', 4, DersTuru.ZORUNLU, self.ts5)


class DipnotMuafiyetiTest(SecmeliDipnotVerisi, TestCase):
    def uygula(self, dipnot, kullanici=None, aciklama='Transkriptte BA'):
        return services.dipnot_muafiyeti_uygula(
            kullanici or self.koordinator, self.ogrenci, dipnot, self.donem, 'BA', aciklama)

    def test_zorunlu_derse_dipnot_muafiyeti(self):
        muafiyet = self.uygula(self.dipnot_zorunlu)
        kalem = self.ogrenci.ders_listesi.get(ders=self.zorunlu)
        self.assertTrue(kalem.tamamlandi)
        self.assertEqual(muafiyet.deneme.durum, DenemeDurumu.MUAF)
        self.assertEqual(muafiyet.deneme.onay_durumu, OnayDurumu.ONAYLANDI)
        kayit = IslemKaydi.objects.get(islem='dipnot_muafiyeti')
        self.assertEqual(kayit.yeni_deger['muaf_ders'], '3301651')
        self.assertEqual(kayit.yeni_deger['ana_dal_notu'], 'BA')

    def test_secmeli_dipnot_bos_yuvaya_yerlesir(self):
        self.uygula(self.dipnot_secmeli)
        bir, iki = self.yuvalar()
        self.assertEqual(bir.secilen_ders, self.sinyal)
        self.assertTrue(bir.tamamlandi)
        self.assertIsNone(iki.secilen_ders)

    def test_ayni_dipnot_iki_kez_uygulanamaz(self):
        self.uygula(self.dipnot_zorunlu)
        with self.assertRaises(services.IslemHatasi):
            self.uygula(self.dipnot_zorunlu)

    def test_iptal_edilen_muafiyet_gecersiz_olur(self):
        muafiyet = self.uygula(self.dipnot_zorunlu)
        services.deneme_iptal(self.koordinator, muafiyet.deneme, 'Belge hatalı')
        muafiyet.refresh_from_db()
        self.assertFalse(muafiyet.gecerli)
        self.assertFalse(self.ogrenci.ders_listesi.get(ders=self.zorunlu).tamamlandi)
        self.assertEqual(DipnotMuafiyeti.objects.count(), 1)  # kayıt silinmez

    def test_gerekce_zorunlu_ve_yalnizca_koordinator(self):
        with self.assertRaises(services.IslemHatasi):
            self.uygula(self.dipnot_zorunlu, aciklama='')
        with self.assertRaises(PermissionDenied):
            self.uygula(self.dipnot_zorunlu, kullanici=self.baskan)
        self.assertFalse(DipnotMuafiyeti.objects.exists())

    def test_baska_protokolun_dipnotu_uygulanamaz(self):
        diger = services.protokol_ekle(self.koordinator, 'Diğer', ProgramTuru.CAP, 'Makine', [(self.zorunlu, 6)])
        dipnot = services.protokol_dipnotu_ekle(self.koordinator, diger, 1, '1', 'X', self.zorunlu, 'm')
        with self.assertRaises(services.IslemHatasi):
            self.uygula(dipnot)

    def test_ekran_koordinator_uygular_baskan_uygulayamaz(self):
        veri = {'dipnot': self.dipnot_zorunlu.pk, 'yil': 2025, 'donem_turu': 'GUZ', 'ana_dal_notu': 'BA',
                'aciklama': 'Transkript'}
        self.client.force_login(self.baskan)
        self.assertEqual(self.client.post(reverse('dipnot_uygula', args=[self.ogrenci.pk]), veri).status_code, 403)
        self.assertFalse(DipnotMuafiyeti.objects.exists())
        self.client.force_login(self.koordinator)
        cevap = self.client.post(reverse('dipnot_uygula', args=[self.ogrenci.pk]), veri, follow=True)
        self.assertContains(cevap, 'Dipnot 4 uygulandı')
        self.assertTrue(DipnotMuafiyeti.objects.exists())

    def test_ogrenci_kendi_sayfasinda_dipnotlari_gorur(self):
        self.uygula(self.dipnot_zorunlu)
        self.client.force_login(self.ogrenci.kullanici)
        cevap = self.client.get(reverse('benim'))
        self.assertContains(cevap, 'Protokol dipnotları')
        self.assertContains(cevap, '3302758 Sayısal Sinyal İşleme')
        self.assertContains(cevap, 'Uygulandı')
        self.assertNotContains(cevap, 'Muafiyeti uygula')  # form yalnızca koordinatörde
