"""Hata sayfaları: yetkisiz veya hatalı istek ham/İngilizce hata yerine Türkçe, sade bir yanıt almalı."""

from django.template.loader import render_to_string
from django.test import Client, TestCase
from django.urls import reverse

from hesaplar.models import Kullanici, Rol

# Ham Django / sunucu hata sayfalarında geçen ifadeler. Hiçbir hata yanıtında görünmemeli.
INGILIZCE_IFADELER = ['Not Found', 'Forbidden', 'Bad Request', 'Server Error', 'Traceback', 'CSRF verification failed']


class HataSayfalariTesti(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.baskan = Kullanici.objects.create_user('baskan_t', password='Gizli.Sifre-2026', rol=Rol.BOLUM_BASKANI)

    def ingilizce_yok(self, cevap):
        icerik = cevap.content.decode()
        for ifade in INGILIZCE_IFADELER:
            self.assertNotIn(ifade, icerik)

    def test_olmayan_sayfa_turkce_404(self):
        cevap = self.client.get('/boyle-bir-sayfa-yok/')
        self.assertEqual(cevap.status_code, 404)
        self.assertContains(cevap, 'Aradığınız sayfa bulunamadı', status_code=404)
        self.ingilizce_yok(cevap)

    def test_yetkisiz_sayfa_turkce_403(self):
        self.client.force_login(self.baskan)
        cevap = self.client.get(reverse('ogrenci_ekle'))
        self.assertEqual(cevap.status_code, 403)
        self.assertContains(cevap, 'görüntüleme yetkiniz yok', status_code=403)
        self.ingilizce_yok(cevap)

    def test_yanlis_yontem_turkce_405(self):
        self.client.force_login(self.baskan)
        cevap = self.client.get(reverse('deneme_onayla', args=[1]))
        self.assertEqual(cevap.status_code, 405)
        self.assertEqual(cevap['Allow'], 'POST')
        self.assertContains(cevap, 'Bu işlem bu şekilde yapılamaz', status_code=405)

    def test_csrf_hatasi_turkce(self):
        istemci = Client(enforce_csrf_checks=True)
        cevap = istemci.post(reverse('giris'), {'username': 'x', 'password': 'y'})
        self.assertEqual(cevap.status_code, 403)
        self.assertContains(cevap, 'güvenlik doğrulamasından geçmedi', status_code=403)
        self.ingilizce_yok(cevap)

    def test_500_sayfasi_baglamsiz_cizilir(self):
        # Sunucu hatasında Django 500.html'i bağlamsız çizer; şablon buna dayanmalı ve ayrıntı vermemeli.
        icerik = render_to_string('500.html')
        self.assertIn('Beklenmeyen bir hata oluştu', icerik)
        self.assertNotIn('Traceback', icerik)
