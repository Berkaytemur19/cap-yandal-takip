from django import template

register = template.Library()

RENKLER = {
    # deneme / kalem durumu
    'GECTI': 'success', 'MUAF': 'info', 'KALDI': 'danger', 'ALINDI': 'primary',
    'PLANLANDI': 'secondary', 'CIKARILDI': 'dark', 'YOK': 'light text-dark',
    # onay durumu
    'BEKLIYOR': 'warning text-dark', 'ONAYLANDI': 'success', 'REDDEDILDI': 'danger', 'IPTAL': 'dark',
    # ders talebi durumu
    'KABUL': 'success', 'RED': 'danger',
    # ek belge isteği durumu
    'YUKLENDI': 'info text-dark',
    # kural uyarısı seviyesi
    'KRITIK': 'danger', 'UYARI': 'warning text-dark', 'BILGI': 'info text-dark',
    # kayıt durumu
    'AKTIF': 'success', 'MEZUN': 'primary', 'SERTIFIKA_ALDI': 'primary', 'KAYDI_SILINDI': 'danger',
}


@register.filter
def rozet(kod):
    """Durum koduna göre Bootstrap rozet rengi döndürür: {{ x.durum|rozet }}"""
    return RENKLER.get(kod, 'secondary')


@register.filter
def esit(a, b):
    """İki değer eşit mi: {% with benim=m.gonderen_id|esit:user.pk %}"""
    return a == b


@register.filter
def tr_buyuk(metin):
    """Türkçe büyük harf: Python'un upper() fonksiyonu 'i'yi 'I' yapar; burada 'İ', 'ı'yı 'I' yapar.

    Kullanım: {{ ders.ad|tr_buyuk }} → "BİLGİSAYAR MÜHENDİSLİĞİNE GİRİŞ"
    """
    return str(metin).replace('i', 'İ').replace('ı', 'I').upper()


# --- Kodların Türkçe gösterimi (bkz. takip/gorunum.py) ---

@register.filter
def islem_adi(kod):
    from takip.gorunum import islem_adi as cevir
    return cevir(kod)


@register.filter
def model_adi(ad):
    from takip.gorunum import model_adi as cevir
    return cevir(ad)


@register.filter
def eski_degerler(kayit):
    from takip.gorunum import degerler
    return degerler(kayit.model_adi, kayit.eski_deger)


@register.filter
def yeni_degerler(kayit):
    from takip.gorunum import degerler
    return degerler(kayit.model_adi, kayit.yeni_deger)


@register.filter
def kural_adi(anahtar):
    from takip.gorunum import kural_adi as cevir
    return cevir(anahtar)
