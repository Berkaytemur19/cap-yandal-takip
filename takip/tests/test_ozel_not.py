"""Koordinatörün öğrenciye görünmeyen özel notu."""

from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse

from takip import services
from takip.models import IslemKaydi, OzelNot, OzelNotDegistirilemez, SilmeYasak

from .yardimci import TestVerisi

GIZLI = 'Danışmanıyla görüşüldü, ailevi sorun var'


class OzelNotServisTest(TestVerisi, TestCase):
    def test_koordinator_yazar_islem_kaydina_duser(self):
        ozel_not = services.ozel_not_ekle(self.koordinator, self.ogrenci_a, f'  {GIZLI}  ')
        self.assertEqual((ozel_not.ogrenci, ozel_not.yazan, ozel_not.metin), (self.ogrenci_a, self.koordinator, GIZLI))
        self.assertTrue(IslemKaydi.objects.filter(islem='ozel_not_ekle', nesne_id=str(ozel_not.pk)).exists())

    def test_baskan_ve_ogrenci_yazamaz(self):
        for kullanici in (self.baskan, self.ogrenci_a.kullanici):
            with self.assertRaises(PermissionDenied):
                services.ozel_not_ekle(kullanici, self.ogrenci_a, GIZLI)
        self.assertFalse(OzelNot.objects.exists())

    def test_bos_ve_cok_uzun_not_eklenemez(self):
        with self.assertRaisesMessage(services.IslemHatasi, 'boş olamaz'):
            services.ozel_not_ekle(self.koordinator, self.ogrenci_a, '   ')
        with self.assertRaisesMessage(services.IslemHatasi, 'en fazla'):
            services.ozel_not_ekle(self.koordinator, self.ogrenci_a, 'a' * 2001)
        self.assertFalse(OzelNot.objects.exists())

    def test_not_degistirilemez_ve_silinemez(self):
        ozel_not = services.ozel_not_ekle(self.koordinator, self.ogrenci_a, GIZLI)
        ozel_not.metin = 'Değiştirilmiş'
        with self.assertRaises(OzelNotDegistirilemez):
            ozel_not.save()
        with self.assertRaises(SilmeYasak):
            ozel_not.delete()
        with self.assertRaises(SilmeYasak):
            OzelNot.objects.all().delete()


class OzelNotEkranTest(TestVerisi, TestCase):
    def setUp(self):
        services.ozel_not_ekle(self.koordinator, self.ogrenci_a, GIZLI)
        self.kart = reverse('ogrenci_detay', args=[self.ogrenci_a.pk])
        self.ekle = reverse('ozel_not_ekle', args=[self.ogrenci_a.pk])

    def test_koordinator_karttan_ekler(self):
        self.client.force_login(self.koordinator)
        self.assertContains(self.client.get(self.kart), GIZLI)
        yanit = self.client.post(self.ekle, {'metin': 'İkinci not'})
        self.assertRedirects(yanit, self.kart)
        self.assertEqual(self.ogrenci_a.ozel_notlar.count(), 2)

    def test_bos_not_formda_hata_verir(self):
        self.client.force_login(self.koordinator)
        self.assertEqual(self.client.post(self.ekle, {'metin': ''}).status_code, 400)
        self.assertEqual(OzelNot.objects.count(), 1)

    def test_baskan_okur_ama_ekleyemez(self):
        self.client.force_login(self.baskan)
        yanit = self.client.get(self.kart)
        self.assertContains(yanit, GIZLI)
        self.assertNotContains(yanit, self.ekle)
        self.assertEqual(self.client.post(self.ekle, {'metin': 'x'}).status_code, 403)
        self.assertEqual(OzelNot.objects.count(), 1)

    def test_ogrenci_hicbir_sayfasinda_goremez_ve_ekleyemez(self):
        self.client.force_login(self.ogrenci_a.kullanici)
        for ad in ('ana_sayfa', 'benim', 'ders_sec', 'belgelerim', 'not_girisi', 'benim_mesajlarim'):
            yanit = self.client.get(reverse(ad), follow=True)
            self.assertEqual(yanit.status_code, 200, ad)
            self.assertNotContains(yanit, GIZLI, msg_prefix=ad)
        self.assertEqual(self.client.get(self.kart).status_code, 403)
        self.assertEqual(self.client.post(self.ekle, {'metin': 'x'}).status_code, 403)
        self.assertEqual(OzelNot.objects.count(), 1)
