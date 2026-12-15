"""Form çıktıları: FORM01 ders kayıt formu ve kabul-ders protokol formu (yetki ve içerik)."""

from django.test import TestCase
from django.urls import reverse

from takip import services
from takip.models import DenemeDurumu

from .yardimci import TestVerisi


class FormCiktilariTest(TestVerisi, TestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        k = cls.koordinator
        cls.kalem1 = cls.ogrenci_a.ders_listesi.get(ders=cls.ders1)
        cls.kalem2 = cls.ogrenci_a.ders_listesi.get(ders=cls.ders2)
        services.deneme_ekle(k, cls.kalem1, cls.donem, DenemeDurumu.ALINDI)
        cls.iptal = services.deneme_ekle(k, cls.kalem2, cls.donem, DenemeDurumu.ALINDI)
        services.deneme_iptal(k, cls.iptal, 'Yanlış girildi')
        services.protokol_dipnotu_ekle(k, cls.protokol, 1, '3302458', 'Veri Yapıları', cls.ders2,
                                       'Öğrenci 3302458 kodlu dersi alırsa 3301354 dersinden muaf sayılır.')
        cls.url = reverse('form_ders_kayit', args=[cls.ogrenci_a.pk, cls.donem.pk])

    def test_koordinator_ders_kayit_formunu_acar(self):
        self.client.force_login(self.koordinator)
        cevap = self.client.get(self.url)
        self.assertContains(cevap, 'ÇİFT ANADAL DERS KAYIT FORMU')
        self.assertContains(cevap, '1001')
        self.assertContains(cevap, '3301156')
        self.assertContains(cevap, 'Teknoloji Fakültesi')
        self.assertNotContains(cevap, '3301354')  # iptal edilen kayıt forma girmez

    def test_ogrenci_yalnizca_kendi_formunu_acar(self):
        self.client.force_login(self.ogrenci_a.kullanici)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.client.force_login(self.ogrenci_b.kullanici)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        url = reverse('form_protokol', args=[self.ogrenci_a.pk])
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_baskan_formlari_gorur(self):
        self.client.force_login(self.baskan)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.get(reverse('form_protokol', args=[self.ogrenci_a.pk])).status_code, 200)

    def test_anonim_giris_sayfasina_yonlenir(self):
        cevap = self.client.get(self.url)
        self.assertEqual(cevap.status_code, 302)
        self.assertIn(reverse('giris'), cevap['Location'])

    def test_kaydi_olmayan_donem_404(self):
        self.client.force_login(self.koordinator)
        cevap = self.client.get(reverse('form_ders_kayit', args=[self.ogrenci_a.pk, self.donem2.pk]))
        self.assertEqual(cevap.status_code, 404)

    def test_protokol_formu_dersleri_ve_dipnotlari_icerir(self):
        self.client.force_login(self.koordinator)
        cevap = self.client.get(reverse('form_protokol', args=[self.ogrenci_a.pk]))
        self.assertContains(cevap, 'ÇİFT ANADAL KABUL ve DERS PROTOKOL FORMU')
        self.assertContains(cevap, 'VERİ YAPILARI VE UYGULAMALARI')
        self.assertContains(cevap, 'Öğrenci 3302458 kodlu dersi alırsa')

    def test_ogrencinin_sayfasinda_form_baglantilari(self):
        self.client.force_login(self.ogrenci_a.kullanici)
        cevap = self.client.get(reverse('benim'))
        self.assertContains(cevap, self.url)
        self.assertContains(cevap, reverse('form_protokol', args=[self.ogrenci_a.pk]))
