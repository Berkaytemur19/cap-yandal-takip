"""İşlem kaydı ve kural kodlarının ekranda Türkçe gösterimi.

Veritabanında kısa, değişmeyen kodlar saklanır (ör. 'deneme_onayla', 'onay_durumu': 'ONAYLANDI');
kullanıcı bunları hiçbir ekranda ham haliyle görmemelidir. Bu modül kodları okunur metne çevirir.
"""

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist
from django.db import models as dj_models

from . import models as takip_modelleri

ISLEM_ADLARI = {
    'ana_dal_gano_gir': 'Ana dal GANO girişi',
    'belge_iste': 'Ek belge istendi',
    'belge_istegi_yanit': 'Ek belge isteği yanıtlandı',
    'belge_onayla': 'Belge onaylandı',
    'belge_reddet': 'Belge reddedildi',
    'belge_yukle': 'Belge yüklendi',
    'deneme_duzelt': 'Ders kaydı düzeltildi',
    'deneme_ekle': 'Ders kaydı eklendi',
    'deneme_iptal': 'Ders kaydı iptal edildi',
    'deneme_not_isle': 'Onaylanan not derse işlendi',
    'deneme_onayla': 'Ders kaydı onaylandı',
    'deneme_reddet': 'Ders kaydı reddedildi',
    'dipnot_muafiyeti': 'Dipnot muafiyeti uygulandı',
    'donem_ekle': 'Akademik dönem eklendi',
    'katalog_ders_aktif': 'Katalog dersi aktifleştirildi',
    'katalog_ders_ekle': 'Kataloğa ders eklendi',
    'katalog_ders_guncelle': 'Katalog dersi güncellendi',
    'katalog_ders_pasif': 'Katalog dersi pasife alındı',
    'kayit_durumu_karari': 'Kayıt durumu kararı',
    'kural_ayari': 'Kural ayarı (yeni sürüm)',
    'liste_ders_cikar': 'Ders listesinden çıkarıldı',
    'liste_ders_ekle': 'Ders listesine eklendi',
    'mesaj_gonder': 'Mesaj gönderildi',
    'not_gir': 'Dönem sonu notu girildi',
    'not_onayla': 'Not onaylandı',
    'not_reddet': 'Not reddedildi',
    'ogrenci_ekle': 'Öğrenci eklendi',
    'ozel_not_ekle': 'Özel not eklendi',
    'protokol_dipnotu_ekle': 'Protokol dipnotu eklendi',
    'protokol_ekle': 'Protokol eklendi',
    'secmeli_ata': 'Seçmeli yuvasına ders atandı',
    'sifre_degistir': 'Şifre değiştirildi',
    'talep_gonder': 'Ders talebi gönderildi',
    'talep_kabul': 'Ders talebi kabul edildi',
    'talep_reddet': 'Ders talebi reddedildi',
    'csv_aktarim': 'CSV toplu aktarım',
}

# Model alanı olmayan, servislerin işlem kaydına eklediği anahtarlar.
EK_ALAN_ADLARI = {
    'dersler': 'dersler',
    'eklenen_ders': 'eklenen ders',
    'secilen_ders': 'atanan ders',
    'dipnot': 'dipnot',
    'ana_dal_dersi': 'ana dal dersi',
    'ana_dal_donemi': 'ana dal dönemi',
    'ana_dal_notu': 'ana dal notu',
    'muaf_ders': 'muaf ders',
    'belge': 'belge',
    'listede': 'listede',
    'dosya': 'dosya',
    'ek': 'ek dosya',
    'metin': 'metin',
    'surum': 'sürüm',
    'eklenen': 'eklenen',
    'atlanan': 'atlanan',
}


def _secenek_etiketleri():
    """Projedeki tüm seçenek kodlarının etiketleri: {'ONAYLANDI': 'Onaylandı', 'GUZ': 'Güz', ...}."""
    etiketler = {}
    for ad in dir(takip_modelleri):
        sinif = getattr(takip_modelleri, ad)
        if isinstance(sinif, type) and issubclass(sinif, dj_models.Choices) and sinif is not dj_models.Choices:
            for kod, etiket in sinif.choices:
                etiketler.setdefault(str(kod), str(etiket))
    from hesaplar.models import Rol
    for kod, etiket in Rol.choices:
        etiketler.setdefault(kod, str(etiket))
    etiketler.update({'True': 'Evet', 'False': 'Hayır'})
    return etiketler


SECENEK_ETIKETLERI = _secenek_etiketleri()


def islem_adi(kod):
    return ISLEM_ADLARI.get(kod, kod.replace('_', ' ').capitalize())


def _model(model_adi):
    for uygulama in ('takip', 'hesaplar'):
        try:
            return apps.get_model(uygulama, model_adi)
        except LookupError:
            continue
    return None


def model_adi(ad):
    model = _model(ad)
    return str(model._meta.verbose_name).capitalize() if model else ad


def alan_adi(model_ad, alan):
    model = _model(model_ad)
    if model is not None:
        try:
            ad = getattr(model._meta.get_field(alan), 'verbose_name', None)  # ters ilişkilerin adı yoktur
        except FieldDoesNotExist:  # alan modelde yoksa servisin eklediği ek anahtardır
            ad = None
        if ad:
            return str(ad)
    return EK_ALAN_ADLARI.get(alan, alan.replace('_', ' '))


def deger_metni(deger):
    if deger is None or deger == '':
        return '—'
    if isinstance(deger, list):
        return ', '.join(deger_metni(d) for d in deger)
    return SECENEK_ETIKETLERI.get(str(deger), str(deger))


def degerler(model_ad, sozluk):
    """İşlem kaydındaki eski/yeni değer sözlüğünü [(alan etiketi, değer metni), ...] listesine çevirir."""
    if not sozluk:
        return []
    return [(alan_adi(model_ad, a), deger_metni(d)) for a, d in sozluk.items()]


def kural_adi(anahtar):
    """Kural anahtarının açıklaması (ör. 'cap.mezuniyet_gano' → 'Mezuniyet için en az ana dal GANO')."""
    ayar = takip_modelleri.KuralAyari.guncel(anahtar)
    return ayar.aciklama if ayar else anahtar
