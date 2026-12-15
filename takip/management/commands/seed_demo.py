"""Demo verisini yükler: katalog, protokoller, kural ayarları, demo hesapları ve öğrenciler.

Kullanım:
    python manage.py migrate
    python manage.py seed_demo

- Tüm veri takip.services üzerinden girilir; her adım İşlem Kaydı'na düşer.
- Tekrar çalıştırılabilir: var olan ders / protokol / ayar / hesap / öğrenci atlanır.
- Bilinen demo şifreleri kullandığı için yalnızca DEBUG açıkken çalışır. Değerlendirme için
  açılan canlı demo sunucusunda bilerek çalıştırmak gerekirse: `seed_demo --canli`.
- Tüm kişiler ve notlar sentetiktir.
"""

import sys

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from hesaplar.models import Kullanici, Rol
from takip import services
from takip.models import (
    BelgeTuru, DenemeDurumu, DipnotMuafiyeti, Ders, DersTuru, KuralAyari, KuralProgrami, Ogrenci, Protokol,
    ProgramTuru,
)

DEMO_SIFRE = 'Demo.2026'


def demo_pdf(metin):
    """Tek sayfalık, içinde tek satır yazı olan geçerli bir PDF üretir (demo belgesi için)."""
    akis = f'BT /F1 14 Tf 72 760 Td ({metin}) Tj ET'.encode('latin-1')
    nesneler = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] '
        b'/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Length %d >>\nstream\n' % len(akis) + akis + b'\nendstream',
    ]
    pdf = b'%PDF-1.4\n'
    konumlar = []
    for i, nesne in enumerate(nesneler, 1):
        konumlar.append(len(pdf))
        pdf += b'%d 0 obj\n' % i + nesne + b'\nendobj\n'
    xref = len(pdf)
    pdf += b'xref\n0 %d\n0000000000 65535 f \n' % (len(nesneler) + 1)
    pdf += b''.join(b'%010d 00000 n \n' % k for k in konumlar)
    pdf += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(nesneler) + 1, xref)
    return pdf

# EEM → Bilgisayar Müh. ÇAP protokolü (CLAUDE.md, toplam 135 AKTS).
# Yarıyıl, ders kodunun 5. hanesidir (3301354 → 3. yarıyıl).
CAP_DERSLERI = [
    ('3301156', 'Bilgisayar Mühendisliğine Giriş', 4),
    ('3301351', 'Nesneye Yönelik Programlama Dili', 4),
    ('3301352', 'İşletim Sistemleri', 4),
    ('3301354', 'Veri Yapıları ve Uygulamaları', 4),
    ('3301452', 'Programlama Dili-2', 4),
    ('3301454', 'Veri Tabanı Yönetim Sistemleri', 5),
    ('3301455', 'Yazılım Mühendisliği', 4),
    ('3301456', 'Mobil Programlama', 4),
    ('3301552', 'Programlama Dili-3', 5),
    ('3301553', 'Veri Haberleşmesi ve Ağlar', 5),
    ('3301651', 'Yapay Zeka', 4),
    ('3301652', 'Otomata Teorisi ve Biçimsel Diller', 4),
    ('3301653', 'Görüntü İşleme', 4),
    ('3301654', 'Mühendislik Tasarımı', 6),
    ('3301751', 'Bilgisayar Mühendisliği Uygulamaları', 4),
    ('3301752', 'Bilgisayar Mimarisi ve Organizasyonu', 4),
    ('3301753', 'Veri Bilimi', 4),
    ('3301851', 'İşletmede Mesleki Eğitim', 20),
    ('3301852', 'Staj 1', 5),
    ('3301853', 'Staj 2', 5),
]

# Teknik seçmeliler: katalogda yer tutucu havuz dersi, protokolde birden çok satır.
# (kod, ad, akts, yarıyıl, protokoldeki adet)
SECMELI_HAVUZLARI = [
    ('TS5', '5. Yarıyıl Teknik Seçmeli', 4, 5, 3),
    ('TS6', '6. Yarıyıl Teknik Seçmeli', 4, 6, 3),
    ('TS7', '7. Yarıyıl Teknik Seçmeli', 4, 7, 2),
]

# Protokol dipnotlarında adı geçen gerçek seçmeli dersler (kod, ad, AKTS, havuz). AKTS, protokoldeki yuva
# değeri (4) kabul edildi.
SECMELI_DERSLER = [
    ('3301561', 'Sinyal İşleme', 4, 'TS5'),
    ('3301568', 'Veri Madenciliği', 4, 'TS5'),
    ('3301663', 'Gömülü Sistemler', 4, 'TS6'),
    ('3301665', 'Robotik', 4, 'TS6'),
    ('3301770', 'Veri İletişim Teknikleri', 4, 'TS7'),
]

# Protokol formunun altındaki özel şartlar (EEM → Bilgisayar). (no, ana dal kodu, ana dal dersi, muaf ders, metin)
CAP_DIPNOTLARI = [
    (1, '3302458', 'Veri Yapıları (4. Yarıyıl Teknik Seçmeli)', '3301354',
     'Öğrenci Elektrik-Elektronik Müh. bölümünden 3302458 kodlu Veri Yapıları (4. Yarıyıl Teknik Seçmeli) dersini '
     'alırsa 3301354 kodlu Veri Yapıları ve Uygulamaları dersinden muaf sayılacaktır.'),
    (2, '3302758', 'Sayısal Sinyal İşleme (7. Yarıyıl Teknik Seçmeli)', '3301561',
     'Öğrenci Elektrik-Elektronik Müh. bölümünden 3302758 kodlu Sayısal Sinyal İşleme (7. Yarıyıl Teknik Seçmeli) '
     'dersini alırsa 3301561 kodlu Sinyal İşleme (5. Yarıyıl Teknik Seçmeli) dersinden muaf sayılacaktır.'),
    (3, '3302459', 'Mühendislik Veri Madenciliği (4. Yarıyıl Teknik Seçmeli)', '3301568',
     'Öğrenci Elektrik-Elektronik Müh. bölümünden 3302459 kodlu Mühendislik Veri Madenciliği (4. Yarıyıl Teknik '
     'Seçmeli) dersini alırsa 3301568 kodlu Veri Madenciliği (5. Yarıyıl Teknik Seçmeli) dersinden muaf sayılacaktır.'),
    (4, '3302561', 'Makine Öğrenmesi ve Yapay Zekâ (5. Yarıyıl Teknik Seçmeli)', '3301651',
     'Öğrenci Elektrik-Elektronik Müh. bölümünden 3302561 kodlu Makine Öğrenmesi ve Yapay Zekâ (5. Yarıyıl Teknik '
     'Seçmeli) dersini alırsa 3301651 kodlu Yapay Zeka dersinden muaf sayılacaktır.'),
    (5, '3302659', 'Görüntü İşleme (6. Yarıyıl Teknik Seçmeli)', '3301653',
     'Öğrenci Elektrik-Elektronik Müh. bölümünden 3302659 kodlu Görüntü İşleme (6. Yarıyıl Teknik Seçmeli) dersini '
     'alırsa 3301653 kodlu Görüntü İşleme dersinden muaf sayılacaktır.'),
    (6, '3302656', 'Gömülü Sistemler (6. Yarıyıl Teknik Seçmeli)', '3301663',
     'Öğrenci Elektrik-Elektronik Müh. bölümünden 3302656 kodlu Gömülü Sistemler (6. Yarıyıl Teknik Seçmeli) '
     'dersini alırsa 3301663 kodlu Gömülü Sistemler (6. Yarıyıl Teknik Seçmeli) dersinden muaf sayılacaktır.'),
    (7, '3302563', 'Robotik Sistemlere Giriş (5. Yarıyıl Teknik Seçmeli)', '3301665',
     'Öğrenci Elektrik-Elektronik Müh. bölümünden 3302563 kodlu Robotik Sistemlere Giriş (5. Yarıyıl Teknik '
     'Seçmeli) dersini alırsa 3301665 kodlu Robotik (6. Yarıyıl Teknik Seçmeli) dersinden muaf sayılacaktır.'),
    (8, '3302556', 'Veri İletişim Teknikleri (5. Yarıyıl Teknik Seçmeli)', '3301770',
     'Öğrenci Elektrik-Elektronik Müh. bölümünden 3302556 kodlu Veri İletişim Teknikleri (5. Yarıyıl Teknik '
     'Seçmeli) dersini alırsa 3301770 kodlu Veri İletişim Teknikleri (7. Yarıyıl Teknik Seçmeli) dersinden muaf '
     'sayılacaktır.'),
]

# Seçmeli yuvası ve dipnot senaryoları (sentetik). Kayıt zaten varsa atlanır.
# yuva: (öğrenci no, havuz kodu, atanacak ders, gerekçe)
YUVA_ATAMALARI = [
    ('24330101', 'TS5', '3301568', 'Öğrenciyle birlikte planlandı (sentetik demo).'),
]
# dipnot: (öğrenci no, dipnot no, ana dal yılı, dönemi, ana dal notu, açıklama)
DIPNOT_SENARYOLARI = [
    ('24330101', 4, 2025, 'GUZ', 'BA', 'Ana dal transkriptinde 3302561 dersi BA ile geçilmiş (sentetik demo).'),
    # Muaf sayılan ders bir 5. yarıyıl seçmelisi: öğrencinin boş TS5 yuvasına yerleşir.
    ('25330102', 2, 2025, 'BAHAR', 'BB', 'Ana dal transkriptinde 3302758 dersi BB ile geçilmiş (sentetik demo).'),
]

# Sentetik yandal protokolü: 7 ders, 30 AKTS (YDP Md 5g: en az 30 AKTS ve 6 ders).
YDP_DERSLERI = ['3301156', '3301351', '3301354', '3301452', '3301454', '3301455', '3301553']

CAP_PROTOKOL_ADI = 'EEM → Bilgisayar Müh. ÇAP'
YDP_PROTOKOL_ADI = 'Makine Müh. → Bilgisayar Müh. Yandal (sentetik)'

# (anahtar, program, değer, açıklama, yönerge maddesi)
KURAL_AYARLARI = [
    ('cap.gano_alt_sinir', ProgramTuru.CAP, '2.50', 'Ana dal GANO bir kez bu değere kadar düşebilir', '9e'),
    ('cap.gano_kayit_silme', ProgramTuru.CAP, '2.72', 'İkinci kez bu değerin altı → kayıt silme uyarısı', '9e'),
    ('cap.ders_almama_donem', ProgramTuru.CAP, '2', 'Mazeretsiz bu kadar dönem ders almama → uyarı', '9d'),
    ('cap.mezuniyet_gano', ProgramTuru.CAP, '2.72', 'Mezuniyet için en az ana dal GANO', '8c'),
    ('cap.toplam_akts', ProgramTuru.CAP, '240', 'Toplam AKTS', '7-2'),
    ('cap.azami_sure_yil', ProgramTuru.CAP, '7', 'Azami süre (yıl)', '8d'),
    ('ydp.min_akts', ProgramTuru.YDP, '30', 'En az AKTS', '5g'),
    ('ydp.min_ders_sayisi', ProgramTuru.YDP, '6', 'En az ders sayısı', '5g'),
    ('ydp.ders_almama_donem', ProgramTuru.YDP, '2', 'Bu kadar dönem ders almama → uyarı', '7-4'),
    ('ydp.ana_dal_gano_uyari', ProgramTuru.YDP, '2.30', 'Ana dal GANO bu değerin altı → uyarı', '7-5'),
    ('ydp.yandal_gano_uyari', ProgramTuru.YDP, '2.00', 'Yandal GANO iki dönem bu değerin altı → uyarı', '7-6'),
    ('ydp.sertifika_gano', ProgramTuru.YDP, '2.00', 'Sertifika için en az yandal GANO', '7-8'),
    ('ydp.ek_sure_yariyil', ProgramTuru.YDP, '2', 'En çok ek süre (yarıyıl)', '7-9'),
] + [
    # Program (yandal) ortalaması için harf notu katsayıları — Lisans Eğitim-Öğretim Yönetmeliği'ndeki karşılıklar.
    (f'not.katsayi.{harf}', KuralProgrami.ORTAK, katsayi, f'{harf} harf notunun katsayısı', 'Lisans yön.')
    for harf, katsayi in [('AA', '4.00'), ('BA', '3.50'), ('BB', '3.00'), ('CB', '2.50'), ('CC', '2.00'),
                          ('DC', '1.50'), ('DD', '1.00'), ('FD', '0.50'), ('FF', '0.00')]
]

GANO_KAYNAGI = 'OBİS transkripti (sentetik demo verisi)'

# gecmis: koordinatörün geriye dönük girdiği onaylı dersler (yıl, dönem, kod, durum, not)
# ogrenci_girisi: öğrencinin bu dönem kendisinin girdiği, onay bekleyen kayıtlar
# cikarilan: koordinatörün gerekçeyle listeden çıkardığı dersler
# talepler: öğrencinin listesinde olmayan ders için koordinatöre gönderdiği talep (katalog kodu, açıklama)
# belgeler: öğrencinin yüklediği, onay bekleyen belge (tür, dosya adı); içerik sentetik PDF
OGRENCILER = [
    {
        'ogrenci_no': '24330101', 'ad': 'Elif', 'soyad': 'Yılmaz',
        'program_turu': ProgramTuru.CAP, 'ana_dal_bolumu': 'Elektrik-Elektronik Müh.',
        'protokol': CAP_PROTOKOL_ADI, 'kabul': (2024, 'GUZ'),
        'gecmis': [
            (2024, 'GUZ', '3301156', DenemeDurumu.GECTI, 'BA'),
            (2024, 'BAHAR', '3301452', DenemeDurumu.GECTI, 'BB'),
            (2024, 'BAHAR', '3301454', DenemeDurumu.GECTI, 'CB'),
            (2025, 'GUZ', '3301351', DenemeDurumu.GECTI, 'AA'),
            (2025, 'GUZ', '3301354', DenemeDurumu.KALDI, 'FF'),
            (2025, 'BAHAR', '3301455', DenemeDurumu.GECTI, 'BB'),
            (2025, 'BAHAR', '3301456', DenemeDurumu.GECTI, 'CC'),
        ],
        'gano': [(2024, 'GUZ', '3.10'), (2025, 'GUZ', '3.05'), (2025, 'BAHAR', '3.12')],
        'ogrenci_girisi': [
            (2026, 'GUZ', '3301354', DenemeDurumu.ALINDI),  # kaldığı dersi tekrar alıyor
            (2026, 'GUZ', '3301552', DenemeDurumu.ALINDI),
        ],
        'cikarilan': [],
        'belgeler': [(BelgeTuru.KAYIT_FORMU, 'imzali_kayit_formu.pdf')],
    },
    {
        'ogrenci_no': '25330102', 'ad': 'Burak', 'soyad': 'Kaya',
        'program_turu': ProgramTuru.CAP, 'ana_dal_bolumu': 'Elektrik-Elektronik Müh.',
        'protokol': CAP_PROTOKOL_ADI, 'kabul': (2025, 'GUZ'),
        'gecmis': [
            (2025, 'GUZ', '3301156', DenemeDurumu.GECTI, 'DC'),
            (2025, 'GUZ', '3301351', DenemeDurumu.KALDI, 'FF'),
            (2025, 'BAHAR', '3301452', DenemeDurumu.GECTI, 'CC'),
            (2025, 'BAHAR', '3301553', DenemeDurumu.MUAF, ''),
        ],
        'gano': [(2025, 'GUZ', '2.65'), (2025, 'BAHAR', '2.55')],
        'ogrenci_girisi': [(2026, 'GUZ', '3301351', DenemeDurumu.PLANLANDI)],
        'cikarilan': [
            ('3301456', 'Ana dalda eşdeğer ders alındı; bölüm kurulu kararıyla çıkarıldı (sentetik).'),
        ],
    },
    {
        'ogrenci_no': '25330201', 'ad': 'Zeynep', 'soyad': 'Arslan',
        'program_turu': ProgramTuru.YDP, 'ana_dal_bolumu': 'Makine Müh.',
        'protokol': YDP_PROTOKOL_ADI, 'kabul': (2025, 'BAHAR'),
        'gecmis': [
            (2025, 'BAHAR', '3301156', DenemeDurumu.GECTI, 'BB'),
            (2025, 'BAHAR', '3301455', DenemeDurumu.GECTI, 'CB'),
        ],
        'gano': [(2025, 'BAHAR', '2.40')],
        'ogrenci_girisi': [(2026, 'GUZ', '3301351', DenemeDurumu.ALINDI)],
        'cikarilan': [],
        'talepler': [('3301753', 'Ana dalımda veri analizi yapıyorum; yandal planıma eklemek istiyorum.')],
    },
    {
        'ogrenci_no': '26330202', 'ad': 'Emre', 'soyad': 'Çelik',
        'program_turu': ProgramTuru.YDP, 'ana_dal_bolumu': 'Makine Müh.',
        'protokol': YDP_PROTOKOL_ADI, 'kabul': (2026, 'GUZ'),
        'gecmis': [], 'gano': [], 'ogrenci_girisi': [], 'cikarilan': [],
    },
]


# Dönem sonu not girişi senaryoları. Öğrenci geçen dönem dersi "alındı" olarak girmiş, koordinatör onaylamış.
# Öğrenciler zaten varsa da (önceki sürümle kurulmuş veritabanı) ayrıca eklenir; kayıt varsa atlanır.
# transkript: True ise öğrenci o dönemin ÇAP/YDP not belgesini yükleyip notunu onaya göndermiştir.
NOT_SENARYOLARI = [
    # Koordinatör "Onay bekleyenler"de notu not belgesiyle karşılaştırıp onaylayabilir.
    {'ogrenci_no': '25330102', 'donem': (2025, 'BAHAR'), 'kod': '3301354', 'transkript': True,
     'harf_notu': 'CC', 'durum': DenemeDurumu.GECTI},
    # Not belgesi yok: öğrenci "Not girişi"nde önce belgeyi yüklemesi gerektiğini görür.
    {'ogrenci_no': '25330201', 'donem': (2025, 'BAHAR'), 'kod': '3301354', 'transkript': False},
]


# Yazışmalar: (gönderen, metin) veya ('istek', belge türü, açıklama). Öğrencinin hiç mesajı yoksa eklenir.
YAZISMALAR = {
    # Koordinatörde okunmamış mesaj rozeti görünür.
    '24330101': [
        ('ogrenci', 'Merhaba hocam, imzalı kayıt formumu Belgelerim sayfasından yükledim. '
                    'Kontrol edebilir misiniz?'),
    ],
    # Açık ek belge isteği: öğrenci Belgelerim'de yükleme formunu görür.
    '25330102': [
        ('istek', BelgeTuru.DIGER, '3301553 dersindeki muafiyetiniz için ana dal danışmanınıza imzalatılmış '
                                   '"Özel Şartlı Derslerin Muafiyeti" formunu yükleyin (sentetik demo).'),
        ('ogrenci', 'Hocam formu danışmanıma imzalatıp bu hafta yükleyeceğim.'),
    ],
    '25330201': [
        ('ogrenci', 'Hocam Veri Bilimi dersi için talep gönderdim, uygun görürseniz listeme ekleyebilir misiniz?'),
        ('koordinator', 'Talebinizi aldım, yandal planınızla birlikte değerlendirip yanıtlayacağım.'),
    ],
}


class Command(BaseCommand):
    help = 'Demo verisini (sentetik) servis katmanı üzerinden yükler. Tekrar çalıştırılabilir.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--canli', action='store_true',
            help='DEBUG kapalıyken de çalıştır (yalnızca sentetik verili demo sunucusu için).',
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options['canli']:
            raise CommandError(
                'seed_demo bilinen demo şifreleri kullanır; yalnızca DEBUG açıkken çalışır. '
                'Sentetik verili demo sunucusunda bilerek çalıştırmak için: seed_demo --canli'
            )
        # Windows'ta çıktı dosyaya/boruya yönlendirilince cp1252 Türkçe harfleri yazamaz.
        if hasattr(sys.stdout, 'reconfigure') and (sys.stdout.encoding or '').lower() != 'utf-8':
            sys.stdout.reconfigure(encoding='utf-8')

        self.sayac = {'eklendi': 0, 'atlandi': 0}
        # Kurallar her öğrenci için bir kez, tüm geçmiş veri girildikten sonra kontrol edilir.
        with transaction.atomic(), services.kontroller_ertelenmis():
            koord = self._hesap('koordinator', Rol.KOORDINATOR, 'Demo', 'Koordinatör')
            self._hesap('baskan', Rol.BOLUM_BASKANI, 'Demo', 'Bölüm Başkanı')
            dersler = self._katalog(koord)
            protokoller = self._protokoller(koord, dersler)
            self._kural_ayarlari(koord)
            for veri in OGRENCILER:
                self._ogrenci(koord, protokoller, veri)
            for veri in NOT_SENARYOLARI:
                self._not_senaryosu(koord, veri)
            self._dipnotlar(koord, protokoller[CAP_PROTOKOL_ADI])
            for veri in YUVA_ATAMALARI:
                self._yuva_atamasi(koord, *veri)
            for veri in DIPNOT_SENARYOLARI:
                self._dipnot_senaryosu(koord, *veri)
            for ogrenci_no, adimlar in YAZISMALAR.items():
                self._yazisma(koord, ogrenci_no, adimlar)

        self.stdout.write(self.style.SUCCESS(
            f"Demo verisi hazır: {self.sayac['eklendi']} kayıt eklendi, {self.sayac['atlandi']} zaten vardı."
        ))
        self.stdout.write(f'\nDemo hesapları (hepsinin şifresi: {DEMO_SIFRE})')
        self.stdout.write('  koordinator  → Koordinatör')
        self.stdout.write('  baskan       → Bölüm Başkanı')
        for veri in OGRENCILER:
            self.stdout.write(f"  {veri['ogrenci_no']:<12} → Öğrenci ({veri['ad']} {veri['soyad']}, "
                              f"{ProgramTuru(veri['program_turu']).label})")

    # -----------------------------------------------------------------------

    def _eklendi(self, eklendi):
        self.sayac['eklendi' if eklendi else 'atlandi'] += 1

    def _hesap(self, kullanici_adi, rol, ad, soyad):
        hesap = Kullanici.objects.filter(username=kullanici_adi).first()
        self._eklendi(hesap is None)
        if hesap is None:
            hesap = Kullanici.objects.create_user(
                kullanici_adi, password=DEMO_SIFRE, rol=rol, first_name=ad, last_name=soyad,
            )
        elif hesap.rol != rol:
            raise CommandError(f"'{kullanici_adi}' hesabı var ama rolü {hesap.rol}; seed devam edemez.")
        return hesap

    def _ders(self, koord, kod, ad, akts, tur, havuz=None):
        ders = Ders.objects.filter(kod=kod).first()
        self._eklendi(ders is None)
        return ders or services.katalog_dersi_ekle(koord, kod, ad, akts, tur, havuz)

    def _katalog(self, koord):
        dersler = {}
        for kod, ad, akts in CAP_DERSLERI:
            dersler[kod] = self._ders(koord, kod, ad, akts, DersTuru.ZORUNLU)
        for kod, ad, akts, _, _ in SECMELI_HAVUZLARI:
            dersler[kod] = self._ders(koord, kod, ad, akts, DersTuru.SECMELI_HAVUZ)
        for kod, ad, akts, havuz in SECMELI_DERSLER:
            dersler[kod] = self._ders(koord, kod, ad, akts, DersTuru.SECMELI, dersler[havuz])
        return dersler

    def _protokoller(self, koord, dersler):
        cap_satirlari = [(dersler[kod], int(kod[4])) for kod, _, _ in CAP_DERSLERI]
        for kod, _, _, yariyil, adet in SECMELI_HAVUZLARI:
            cap_satirlari += [(dersler[kod], yariyil)] * adet
        cap_satirlari.sort(key=lambda satir: satir[1])
        ydp_satirlari = [(dersler[kod], int(kod[4])) for kod in YDP_DERSLERI]

        protokoller = {}
        for ad, program, ana_dal, satirlar in [
            (CAP_PROTOKOL_ADI, ProgramTuru.CAP, 'Elektrik-Elektronik Müh.', cap_satirlari),
            (YDP_PROTOKOL_ADI, ProgramTuru.YDP, 'Makine Müh.', ydp_satirlari),
        ]:
            protokol = Protokol.objects.filter(ad=ad).first()
            self._eklendi(protokol is None)
            protokoller[ad] = protokol or services.protokol_ekle(koord, ad, program, ana_dal, satirlar)
        return protokoller

    def _kural_ayarlari(self, koord):
        # Var olan ayara dokunulmaz: koordinatör değiştirdiyse seed onu eski değere döndürmesin.
        for anahtar, program, deger, aciklama, madde in KURAL_AYARLARI:
            yok = KuralAyari.guncel(anahtar) is None
            self._eklendi(yok)
            if yok:
                services.kural_ayari_belirle(koord, anahtar, program, deger, aciklama, madde)

    def _ogrenci(self, koord, protokoller, veri):
        if Ogrenci.objects.filter(ogrenci_no=veri['ogrenci_no']).exists():
            self._eklendi(False)
            return
        self._eklendi(True)

        donem = lambda yil, tur: services.donem_bul_veya_ekle(koord, yil, tur)  # noqa: E731
        ogrenci, _ = services.ogrenci_ekle(
            koord,
            ogrenci_no=veri['ogrenci_no'], ad=veri['ad'], soyad=veri['soyad'],
            okul_eposta=f"{veri['ogrenci_no']}@ogr.example.edu.tr",
            program_turu=veri['program_turu'], ana_dal_bolumu=veri['ana_dal_bolumu'],
            protokol=protokoller[veri['protokol']], kabul_donemi=donem(*veri['kabul']),
            sifre=DEMO_SIFRE,
        )
        kalem = lambda kod: ogrenci.ders_listesi.get(ders__kod=kod, listede=True)  # noqa: E731

        for yil, tur, kod, durum, harf_notu in veri['gecmis']:
            services.deneme_ekle(koord, kalem(kod), donem(yil, tur), durum, harf_notu, geriye_donuk=True)
        for yil, tur, gano in veri['gano']:
            services.ana_dal_gano_gir(koord, ogrenci, donem(yil, tur), gano, GANO_KAYNAGI)
        for kod, gerekce in veri['cikarilan']:
            services.listeden_ders_cikar(koord, kalem(kod), gerekce)
        for yil, tur, kod, durum in veri['ogrenci_girisi']:
            services.deneme_ekle(ogrenci.kullanici, kalem(kod), donem(yil, tur), durum)
        for kod, aciklama in veri.get('talepler', []):
            services.talep_gonder(ogrenci.kullanici, aciklama, ders=Ders.objects.get(kod=kod))
        for tur, dosya_adi in veri.get('belgeler', []):
            icerik = demo_pdf(f'SENTETIK DEMO BELGESI - {veri["ogrenci_no"]} - {tur}')
            services.belge_yukle(ogrenci.kullanici, tur, SimpleUploadedFile(dosya_adi, icerik))

    def _not_senaryosu(self, koord, veri):
        ogrenci = Ogrenci.objects.get(ogrenci_no=veri['ogrenci_no'])
        donem = services.donem_bul_veya_ekle(koord, *veri['donem'])
        kalem = ogrenci.ders_listesi.get(ders__kod=veri['kod'], listede=True)
        if kalem.denemeler.filter(donem=donem).exists():
            self._eklendi(False)
            return
        self._eklendi(True)

        deneme = services.deneme_ekle(ogrenci.kullanici, kalem, donem, DenemeDurumu.ALINDI)
        services.deneme_onayla(koord, deneme)
        if veri['transkript']:
            yil, tur = veri['donem']
            icerik = demo_pdf(f'SENTETIK CAP/YDP NOT BELGESI - {ogrenci.ogrenci_no} - {yil} {tur} - '
                              f'{veri["kod"]} {veri["harf_notu"]}')
            services.belge_yukle(ogrenci.kullanici, BelgeTuru.TRANSKRIPT,
                                 SimpleUploadedFile('not_belgesi.pdf', icerik), donem)
            services.not_gir(ogrenci.kullanici, [(deneme, veri['harf_notu'], veri['durum'])])

    def _yazisma(self, koord, ogrenci_no, adimlar):
        ogrenci = Ogrenci.objects.get(ogrenci_no=ogrenci_no)
        if ogrenci.mesajlar.exists():
            self._eklendi(False)
            return
        self._eklendi(True)
        for adim in adimlar:
            if adim[0] == 'istek':
                services.belge_iste(koord, ogrenci, adim[1], adim[2])
            elif adim[0] == 'ogrenci':
                services.mesaj_gonder(ogrenci.kullanici, adim[1])
            else:
                services.mesaj_gonder(koord, adim[1], ogrenci=ogrenci)

    def _dipnotlar(self, koord, protokol):
        for no, kod, ad, muaf_kod, metin in CAP_DIPNOTLARI:
            yok = not protokol.dipnotlar.filter(no=no).exists()
            self._eklendi(yok)
            if yok:
                services.protokol_dipnotu_ekle(koord, protokol, no, kod, ad, Ders.objects.get(kod=muaf_kod), metin)

    def _yuva_atamasi(self, koord, ogrenci_no, havuz_kodu, ders_kodu, gerekce):
        ogrenci = Ogrenci.objects.get(ogrenci_no=ogrenci_no)
        ders = Ders.objects.get(kod=ders_kodu)
        if ogrenci.ders_listesi.filter(secilen_ders=ders).exists():
            self._eklendi(False)
            return
        self._eklendi(True)
        yuva = ogrenci.ders_listesi.filter(listede=True, ders__kod=havuz_kodu, secilen_ders__isnull=True).first()
        services.secmeli_ata(koord, yuva, ders, gerekce)

    def _dipnot_senaryosu(self, koord, ogrenci_no, no, yil, tur, notu, aciklama):
        ogrenci = Ogrenci.objects.get(ogrenci_no=ogrenci_no)
        dipnot = ogrenci.protokol.dipnotlar.get(no=no)
        if DipnotMuafiyeti.objects.filter(ogrenci=ogrenci, dipnot=dipnot).exists():
            self._eklendi(False)
            return
        self._eklendi(True)
        donem = services.donem_bul_veya_ekle(koord, yil, tur)
        services.dipnot_muafiyeti_uygula(koord, ogrenci, dipnot, donem, notu, aciklama)
