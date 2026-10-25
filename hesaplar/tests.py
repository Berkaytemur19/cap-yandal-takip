from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from hesaplar.models import Kullanici, Rol
from hesaplar.yetki import istemci_ip
from takip.models import IslemKaydi


class IstemciIpTest(SimpleTestCase):
    """Giriş kilidi (django-axes) için kullanılan IP: proxy başlığına yalnızca canlıda güvenilir."""

    def _istek(self):
        return RequestFactory().get('/', REMOTE_ADDR='10.0.0.1', HTTP_X_REAL_IP='203.0.113.7')

    @override_settings(PROXY_ARKASINDA=True)
    def test_proxy_arkasinda_x_real_ip_kullanilir(self):
        self.assertEqual(istemci_ip(self._istek()), '203.0.113.7')

    @override_settings(PROXY_ARKASINDA=False)
    def test_yerelde_baslik_taklit_edilemez(self):
        self.assertEqual(istemci_ip(self._istek()), '10.0.0.1')


class SifreDegistirTest(TestCase):
    ESKI = 'Eski.Sifre.2026'
    YENI = 'Yeni.Sifre.2026'

    def setUp(self):
        self.kullanici = Kullanici.objects.create_user('25330999', password=self.ESKI, rol=Rol.OGRENCI)
        self.client.force_login(self.kullanici)

    def _gonder(self, eski, yeni1, yeni2=None):
        return self.client.post(reverse('sifre_degistir'), {
            'old_password': eski, 'new_password1': yeni1, 'new_password2': yeni2 or yeni1,
        })

    def _sifre_dogru_mu(self, sifre):
        self.kullanici.refresh_from_db()
        return self.kullanici.check_password(sifre)

    def test_giris_yapmadan_acilmaz(self):
        self.client.logout()
        yanit = self.client.get(reverse('sifre_degistir'))
        self.assertRedirects(yanit, f"{reverse('giris')}?next={reverse('sifre_degistir')}")

    def test_her_rol_sayfayi_acar(self):
        for rol in (Rol.KOORDINATOR, Rol.BOLUM_BASKANI):
            k = Kullanici.objects.create_user(f'k_{rol}', password=self.ESKI, rol=rol)
            self.client.force_login(k)
            self.assertEqual(self.client.get(reverse('sifre_degistir')).status_code, 200)

    def test_sifre_degisir_oturum_acik_kalir_kayit_dusulur(self):
        yanit = self._gonder(self.ESKI, self.YENI)
        self.assertRedirects(yanit, reverse('ana_sayfa'), fetch_redirect_response=False)
        self.assertTrue(self._sifre_dogru_mu(self.YENI))
        self.assertEqual(self.client.get(reverse('sifre_degistir')).status_code, 200)  # hâlâ girişli
        kayit = IslemKaydi.objects.get(islem='sifre_degistir')
        self.assertEqual(kayit.kullanici, self.kullanici)
        self.assertNotIn(self.YENI, str(kayit.yeni_deger) + kayit.aciklama)

    def test_eski_sifre_yanlissa_degismez(self):
        yanit = self._gonder('yanlis-sifre', self.YENI)
        self.assertEqual(yanit.status_code, 200)
        self.assertTrue(self._sifre_dogru_mu(self.ESKI))
        self.assertFalse(IslemKaydi.objects.filter(islem='sifre_degistir').exists())

    def test_zayif_veya_uyusmayan_sifre_reddedilir(self):
        for yeni1, yeni2 in [('12345678', '12345678'), ('kisa', 'kisa'), (self.YENI, self.YENI + 'x')]:
            self.assertEqual(self._gonder(self.ESKI, yeni1, yeni2).status_code, 200)
        self.assertTrue(self._sifre_dogru_mu(self.ESKI))

    def test_korunan_demo_hesabinda_degismez(self):
        with self.settings(KORUNAN_HESAPLAR={'25330999'}):
            self.assertContains(self.client.get(reverse('sifre_degistir')), 'ortak bir demo hesabı')
            self._gonder(self.ESKI, self.YENI)
        self.assertTrue(self._sifre_dogru_mu(self.ESKI))
        self.assertFalse(IslemKaydi.objects.filter(islem='sifre_degistir').exists())
