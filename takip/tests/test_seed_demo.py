"""seed_demo komutunun beklenen demo verisini kurduğunu ve tekrar çalıştırılabildiğini doğrular."""

import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from hesaplar.models import Kullanici
from takip import services
from takip.management.commands.seed_demo import DEMO_SIFRE
from takip.models import (
    Belge, BelgeDurumu, BelgeIstegi, BelgeTuru, DenemeDurumu, DersDenemesi, DersTalebi, IslemKaydi, KuralAyari,
    KuralUyarisi, Mesaj, NotGirisi, Ogrenci, OnayDurumu, Protokol, ProgramTuru, TalepDurumu,
)


def _seed():
    call_command('seed_demo', stdout=StringIO())


@override_settings(DEBUG=True)
class SeedDemoTest(TestCase):
    @classmethod
    def setUpClass(cls):
        # Demo belgesi gerçek korumali_dosyalar klasörüne değil geçici klasöre yazılır.
        cls.depo_koku = Path(tempfile.mkdtemp())
        cls.depo_ayari = override_settings(KORUMALI_DOSYA_KOKU=cls.depo_koku)
        cls.depo_ayari.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.depo_ayari.disable()
        shutil.rmtree(cls.depo_koku, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            _seed()

    def test_cap_protokolu_135_akts(self):
        protokol = Protokol.objects.get(program_turu=ProgramTuru.CAP)
        satirlar = protokol.dersler.select_related('ders')
        self.assertEqual(sum(s.ders.akts for s in satirlar), 135)
        self.assertEqual(satirlar.filter(ders__kod='TS5').count(), 3)

    def test_cap_protokolunun_8_dipnotu_ve_ornek_muafiyetler(self):
        protokol = Protokol.objects.get(program_turu=ProgramTuru.CAP)
        self.assertEqual(protokol.dipnotlar.count(), 8)
        # Dipnot 2 bir 5. yarıyıl seçmelisine muafiyet verir: Burak'ın boş TS5 yuvasına yerleşmiş olmalı.
        burak = Ogrenci.objects.get(ogrenci_no='25330102')
        yuva = burak.ders_listesi.get(secilen_ders__kod='3301561')
        self.assertEqual(yuva.ders.kod, 'TS5')
        self.assertTrue(yuva.tamamlandi)
        elif_ = Ogrenci.objects.get(ogrenci_no='24330101')
        self.assertTrue(elif_.ders_listesi.get(ders__kod='3301651').tamamlandi)

    def test_ydp_protokolu_yonerge_alt_sinirini_karsilar(self):
        satirlar = Protokol.objects.get(program_turu=ProgramTuru.YDP).dersler.select_related('ders')
        self.assertGreaterEqual(sum(s.ders.akts for s in satirlar), 30)
        self.assertGreaterEqual(satirlar.count(), 6)

    def test_kural_ayarlari(self):
        self.assertEqual(KuralAyari.objects.count(), 22)  # 13 yönerge eşiği + 9 harf katsayısı
        self.assertEqual(str(KuralAyari.guncel('cap.mezuniyet_gano').deger), '2.72')

    def test_ogrenciler_ve_ders_gecmisi(self):
        self.assertEqual(Ogrenci.objects.filter(program_turu=ProgramTuru.CAP).count(), 2)
        self.assertEqual(Ogrenci.objects.filter(program_turu=ProgramTuru.YDP).count(), 2)
        elif_ = Ogrenci.objects.get(ogrenci_no='24330101')
        self.assertEqual(elif_.ders_ozeti()['tamamlanan_akts'], 29)  # 25 geçilen + 4 dipnot 4 muafiyeti (Yapay Zeka)
        self.assertEqual(elif_.gano_kayitlari.count(), 3)
        # Kaldığı ders iki denemeyle görünür: eski KALDI (onaylı) + bu dönem ALINDI (bekliyor).
        denemeler = DersDenemesi.objects.filter(liste_kalemi__ogrenci=elif_, liste_kalemi__ders__kod='3301354')
        self.assertEqual(sorted(denemeler.values_list('onay_durumu', flat=True)),
                         [OnayDurumu.BEKLIYOR, OnayDurumu.ONAYLANDI])

    def test_ogrenci_girisleri_onay_bekler(self):
        self.assertEqual(DersDenemesi.objects.filter(onay_durumu=OnayDurumu.BEKLIYOR).count(), 4)

    def test_bekleyen_demo_belgesi(self):
        belge = Belge.objects.get(tur=BelgeTuru.KAYIT_FORMU)
        self.assertEqual((belge.ogrenci.ogrenci_no, belge.durum), ('24330101', BelgeDurumu.BEKLIYOR))
        self.assertEqual(belge.mime_turu, 'application/pdf')
        self.assertTrue((self.depo_koku / belge.dosya_yolu).is_file())

    def test_not_girisi_senaryolari(self):
        # Burak: geçen dönemin notu, not belgesiyle birlikte koordinatör onayı bekliyor.
        giris = NotGirisi.objects.get()
        self.assertEqual(giris.deneme.liste_kalemi.ogrenci.ogrenci_no, '25330102')
        self.assertEqual((giris.harf_notu, giris.durum, giris.onay_durumu),
                         ('CC', DenemeDurumu.GECTI, OnayDurumu.BEKLIYOR))
        self.assertEqual((giris.transkript.tur, giris.transkript.donem), (BelgeTuru.TRANSKRIPT, giris.deneme.donem))
        # Zeynep: notu girilebilecek bir dersi var ama o dönemin not belgesi yok.
        zeynep = Ogrenci.objects.get(ogrenci_no='25330201')
        [deneme] = services.not_girilebilir_denemeler(zeynep)
        self.assertIsNone(services.donem_transkripti(zeynep, deneme.donem))

    def test_yazismalar_ve_belge_istegi(self):
        self.assertEqual(Mesaj.objects.count(), 5)
        istek = BelgeIstegi.objects.get()
        self.assertEqual((istek.ogrenci.ogrenci_no, istek.durum[0]), ('25330102', 'BEKLIYOR'))
        koord = Kullanici.objects.get(username='koordinator')
        self.assertEqual(services.okunmamis_mesaj_sayisi(koord), 3)

    def test_kural_uyarilari(self):
        # Burak'ın ana dal GANO'su iki dönem 2.72 altında (2.65, 2.55): ÇAP Md 9e kayıt silme uyarısı.
        uyari = KuralUyarisi.objects.get()
        self.assertEqual((uyari.ogrenci.ogrenci_no, uyari.kod, uyari.seviye), ('25330102', 'cap.gano', 'KRITIK'))
        self.assertEqual(uyari.kurallar['cap.gano_kayit_silme'], {'deger': '2.72', 'surum': 1, 'madde': '9e'})
        self.assertTrue(uyari.acik)  # toplu girişte ara durumlar için geçici uyarı açılıp kapanmadı

    def test_bekleyen_ders_talebi(self):
        talep = DersTalebi.objects.get()
        self.assertEqual((talep.ogrenci.ogrenci_no, talep.ders.kod), ('25330201', '3301753'))
        self.assertEqual(talep.durum, TalepDurumu.BEKLIYOR)

    def test_her_sey_islem_kaydina_duser(self):
        self.assertEqual(IslemKaydi.objects.filter(islem='ogrenci_ekle').count(), 4)
        self.assertTrue(IslemKaydi.objects.filter(islem='liste_ders_cikar').exists())

    def test_demo_hesaplariyla_giris(self):
        for kullanici_adi, hedef in [('koordinator', 'ana_sayfa'), ('baskan', 'ana_sayfa'), ('24330101', 'benim')]:
            cevap = self.client.post(reverse('giris'), {'username': kullanici_adi, 'password': DEMO_SIFRE},
                                     follow=True)
            self.assertEqual(cevap.redirect_chain[-1][0], reverse(hedef), kullanici_adi)
            self.client.post(reverse('cikis'))

    def test_tekrar_calistirinca_cogaltmaz(self):
        onceki = (Kullanici.objects.count(), Ogrenci.objects.count(), DersDenemesi.objects.count(),
                  KuralAyari.objects.count(), IslemKaydi.objects.count())
        _seed()
        sonraki = (Kullanici.objects.count(), Ogrenci.objects.count(), DersDenemesi.objects.count(),
                   KuralAyari.objects.count(), IslemKaydi.objects.count())
        self.assertEqual(onceki, sonraki)


class SeedDemoGuvenlikTest(TestCase):
    @override_settings(DEBUG=False)
    def test_debug_kapaliyken_calismaz(self):
        with self.assertRaises(CommandError):
            _seed()
        self.assertFalse(Kullanici.objects.filter(username='koordinator').exists())

    @override_settings(DEBUG=False)
    def test_canli_bayragiyla_debug_kapaliyken_calisir(self):
        depo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, depo, ignore_errors=True)
        with override_settings(KORUMALI_DOSYA_KOKU=depo):
            call_command('seed_demo', '--canli', stdout=StringIO())
        self.assertTrue(Kullanici.objects.get(username='koordinator').check_password(DEMO_SIFRE))
