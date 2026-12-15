"""Ekranlar. Her view @rol_gerekli ile sunucu tarafında korunur.

Veriyi değiştiren view'lar işi services modülüne bırakır; burada doğrudan .save() yapılmaz.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, Max, Q, Value, When
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from hesaplar.models import Rol
from hesaplar.yetki import rol_gerekli

from . import csv_aktarim, kurallar, services
from .forms import (
    BelgeIstegiForm, BelgeYukleForm, DenemeDuzeltForm, DenemeForm, DipnotMuafiyetiForm, DersForm, DersSecForm,
    GanoForm, IstekYanitForm, KararForm, KoordinatorBelgeForm, KuralAyariForm, ListeyeDersEkleForm, MesajForm,
    OgrenciEkleForm, OzelNotForm, SecmeliAtaForm, TalepForm,
)
from .models import (
    AkademikDonem, Belge, BelgeDurumu, DenemeDurumu, BelgeIstegi, BelgeTuru, Ders, DersDenemesi, DersTalebi, HarfNotu, IslemKaydi,
    KuralAyari, KuralUyarisi, Mesaj, NotGirisi, Ogrenci, OgrenciDers, OnayDurumu, ProgramTuru, TalepDurumu,
    UyariSeviyesi,
)

KOORD = Rol.KOORDINATOR
BASKAN = Rol.BOLUM_BASKANI
OGRENCI = Rol.OGRENCI


# ---------------------------------------------------------------------------
# Ana sayfa
# ---------------------------------------------------------------------------

@login_required
def ana_sayfa(request):
    """Role göre ana sayfa. Öğrenci kendi sayfasına yönlendirilir."""
    if request.user.ogrenci_mi:
        return redirect('benim')
    if request.user.rol not in (KOORD, BASKAN):
        # Rolü olmayan hesap (ör. rol seçilmeden açılmış süper kullanıcı) hiçbir şey göremez.
        return render(request, 'takip/rol_yok.html', status=403)

    sayilar = Ogrenci.objects.aggregate(
        cap=Count('pk', filter=Q(program_turu=ProgramTuru.CAP, kayit_durumu='AKTIF')),
        ydp=Count('pk', filter=Q(program_turu=ProgramTuru.YDP, kayit_durumu='AKTIF')),
    )
    sayilar['bekleyen'] = (DersDenemesi.objects.filter(onay_durumu=OnayDurumu.BEKLIYOR).count()
                           + NotGirisi.objects.filter(onay_durumu=OnayDurumu.BEKLIYOR).count())
    sayilar['aktif_ders'] = Ders.objects.filter(aktif=True).count()
    sayilar['talep'] = DersTalebi.objects.filter(durum=TalepDurumu.BEKLIYOR).count()
    sayilar['belge'] = Belge.objects.filter(durum=BelgeDurumu.BEKLIYOR).count()
    sayilar['uyari'] = KuralUyarisi.objects.filter(
        kapanma_tarihi__isnull=True, seviye__in=[UyariSeviyesi.KRITIK, UyariSeviyesi.UYARI]).count()
    son_islemler = IslemKaydi.objects.select_related('kullanici')[:8]
    return render(request, 'takip/ana_sayfa.html', {'sayilar': sayilar, 'son_islemler': son_islemler})


# ---------------------------------------------------------------------------
# Öğrenci listesi ve detay (koordinatör + bölüm başkanı)
# ---------------------------------------------------------------------------

@rol_gerekli(KOORD, BASKAN)
def ogrenci_listesi(request):
    ogrenciler = Ogrenci.objects.select_related('kabul_donemi', 'protokol')
    program = request.GET.get('program', '')
    if program in ProgramTuru.values:
        ogrenciler = ogrenciler.filter(program_turu=program)
    q = request.GET.get('q', '').strip()
    if q:
        ogrenciler = ogrenciler.filter(
            Q(ogrenci_no__icontains=q) | Q(ad__icontains=q) | Q(soyad__icontains=q)
        )
    return render(request, 'takip/ogrenci_listesi.html', {
        'ogrenciler': ogrenciler, 'program': program, 'q': q, 'programlar': ProgramTuru.choices,
    })


def _dipnot_durumlari(ogrenci):
    """Protokol dipnotları ve öğrenciye uygulanıp uygulanmadığı: [(dipnot, geçerli muafiyet veya None), ...]."""
    uygulananlar = {
        m.dipnot_id: m for m in ogrenci.dipnot_muafiyetleri.select_related('deneme', 'ana_dal_donemi')
        if m.gecerli
    }
    return [(d, uygulananlar.get(d.pk)) for d in ogrenci.protokol.dipnotlar.select_related('muaf_ders')]


def _ders_listesi_baglami(ogrenci):
    kalemler = list(
        ogrenci.ders_listesi.select_related('ders', 'secilen_ders', 'cikaran')
        .prefetch_related('denemeler__donem', 'denemeler__not_girisleri', 'denemeler__dipnot_muafiyeti__dipnot')
        .order_by('yariyil', 'ders__kod')
    )
    dipnotlar = _dipnot_durumlari(ogrenci)
    # Ders listesinde hangi dersin yanında dipnot işareti çıkacağı: {ders_id: [no, ...]}
    dipnot_isaretleri = {}
    for d, _ in dipnotlar:
        dipnot_isaretleri.setdefault(d.muaf_ders_id, []).append(d.no)
    for k in kalemler:
        k.dipnot_nolari = dipnot_isaretleri.get(k.gorunen_ders.pk, [])
    return {
        'dipnotlar': dipnotlar,
        'form_donemleri': form_donemleri(ogrenci),
        'ogrenci': ogrenci,
        'kalemler': [k for k in kalemler if k.listede],
        'cikarilanlar': [k for k in kalemler if not k.listede],
        'ozet': ogrenci.ders_ozeti(),
        'gano_kayitlari': ogrenci.gano_kayitlari.filter(iptal=False).select_related('donem'),
    }


def _ogrenci_detay_sayfasi(request, ogrenci, **formlar):
    """Öğrenci kartı. Koordinatöre işlem formları da gösterilir; hatalı form geri gönderilirse onu kullanır."""
    baglam = _ders_listesi_baglami(ogrenci)
    baglam['belgeler'] = ogrenci.belgeler.select_related('donem')
    baglam['istekler'] = ogrenci.belge_istekleri.select_related('donem', 'belge', 'isteyen')
    baglam.update(_uyari_baglami(ogrenci))
    baglam['mesaj_sayisi'] = ogrenci.mesajlar.count()
    baglam['ozel_notlar'] = ogrenci.ozel_notlar.select_related('yazan')
    if request.user.rol == KOORD:
        donemler = services.belge_donemleri(ogrenci)
        baglam['gano_form'] = formlar.get('gano_form') or GanoForm()
        baglam['liste_form'] = formlar.get('liste_form') or ListeyeDersEkleForm()
        baglam['ozel_not_form'] = formlar.get('ozel_not_form') or OzelNotForm()
        baglam['belge_form'] = formlar.get('belge_form') or KoordinatorBelgeForm(donemler=donemler)
        baglam['istek_form'] = formlar.get('istek_form') or BelgeIstegiForm(donemler=donemler)
        baglam['dipnot_form'] = formlar.get('dipnot_form') or DipnotMuafiyetiForm(ogrenci=ogrenci)
        baglam['karar_form'] = formlar.get('karar_form') or KararForm(
            ogrenci=ogrenci, secenekler=services.KARARLAR[ogrenci.program_turu])
    return render(request, 'takip/ogrenci_detay.html', baglam, status=400 if formlar else 200)


@rol_gerekli(KOORD, BASKAN)
def ogrenci_detay(request, pk):
    ogrenci = get_object_or_404(Ogrenci.objects.select_related('kabul_donemi', 'protokol'), pk=pk)
    return _ogrenci_detay_sayfasi(request, ogrenci)


def _form_hatalari(form):
    """Satır içi formların hatalarını tek mesaja çevirir (sayfa yönlendirmeyle yeniden açılır)."""
    return ' '.join(f'{form.fields[a].label if a in form.fields else ""}: {h}'.lstrip(': ')
                    for a, hatalar in form.errors.items() for h in hatalar)


# ---------------------------------------------------------------------------
# Koordinatörün öğrenci kartındaki işlemleri
# ---------------------------------------------------------------------------

@require_POST
@rol_gerekli(KOORD)
def gano_gir(request, pk):
    ogrenci = get_object_or_404(Ogrenci, pk=pk)
    form = GanoForm(request.POST)
    if form.is_valid():
        v = form.cleaned_data
        try:
            with transaction.atomic():
                donem = services.donem_bul_veya_ekle(request.user, v['yil'], v['donem_turu'])
                services.ana_dal_gano_gir(request.user, ogrenci, donem, v['gano'], v['kaynak'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'{donem} GANO kaydı eklendi.')
            return redirect('ogrenci_detay', pk=ogrenci.pk)
    return _ogrenci_detay_sayfasi(request, ogrenci, gano_form=form)


@require_POST
@rol_gerekli(KOORD)
def ozel_not_ekle(request, pk):
    ogrenci = get_object_or_404(Ogrenci, pk=pk)
    form = OzelNotForm(request.POST)
    if form.is_valid():
        try:
            services.ozel_not_ekle(request.user, ogrenci, form.cleaned_data['metin'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, 'Özel not eklendi.')
            return redirect('ogrenci_detay', pk=ogrenci.pk)
    return _ogrenci_detay_sayfasi(request, ogrenci, ozel_not_form=form)


@require_POST
@rol_gerekli(KOORD)
def listeye_ders_ekle(request, pk):
    ogrenci = get_object_or_404(Ogrenci, pk=pk)
    form = ListeyeDersEkleForm(request.POST)
    if form.is_valid():
        v = form.cleaned_data
        try:
            services.listeye_ders_ekle(request.user, ogrenci, v['ders'], v['gerekce'].strip(), v['yariyil'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'{v["ders"]} ders listesine eklendi.')
            return redirect('ogrenci_detay', pk=ogrenci.pk)
    return _ogrenci_detay_sayfasi(request, ogrenci, liste_form=form)


@require_POST
@rol_gerekli(KOORD)
def dipnot_uygula(request, pk):
    ogrenci = get_object_or_404(Ogrenci.objects.select_related('protokol'), pk=pk)
    form = DipnotMuafiyetiForm(request.POST, ogrenci=ogrenci)
    if form.is_valid():
        v = form.cleaned_data
        try:
            with transaction.atomic():
                donem = services.donem_bul_veya_ekle(request.user, v['yil'], v['donem_turu'])
                muafiyet = services.dipnot_muafiyeti_uygula(
                    request.user, ogrenci, v['dipnot'], donem, v['ana_dal_notu'], v['aciklama'], v['belge'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'Dipnot {muafiyet.dipnot.no} uygulandı: {muafiyet.dipnot.muaf_ders} muaf sayıldı.')
            return redirect('ogrenci_detay', pk=ogrenci.pk)
    return _ogrenci_detay_sayfasi(request, ogrenci, dipnot_form=form)


@require_POST
@rol_gerekli(KOORD)
def secmeli_ata(request, pk):
    kalem = get_object_or_404(OgrenciDers.objects.select_related('ders'), pk=pk)
    form = SecmeliAtaForm(request.POST, kalem=kalem)
    if not form.is_valid():
        messages.error(request, _form_hatalari(form))
        return redirect('kalem_detay', pk=kalem.pk)
    try:
        services.secmeli_ata(request.user, kalem, form.cleaned_data['ders'], form.cleaned_data['gerekce'].strip())
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{kalem.ders.ad} yuvasına {form.cleaned_data["ders"]} atandı.')
    return redirect('kalem_detay', pk=kalem.pk)


@rol_gerekli(KOORD)
def kalem_detay(request, pk):
    """Öğrencinin listesindeki bir ders: denemeleri, yeni deneme girişi, düzeltme ve iptal."""
    kalem = get_object_or_404(OgrenciDers.objects.select_related('ogrenci', 'ders', 'secilen_ders'), pk=pk)
    form = DenemeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        v = form.cleaned_data
        try:
            with transaction.atomic():
                donem = services.donem_bul_veya_ekle(request.user, v['yil'], v['donem_turu'])
                services.deneme_ekle(request.user, kalem, donem, v['durum'], v['harf_notu'], v['geriye_donuk'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'{donem} kaydı eklendi.')
            return redirect('kalem_detay', pk=kalem.pk)

    denemeler = kalem.denemeler.select_related('donem', 'giren', 'onaylayan')
    satirlar = [(d, DenemeDuzeltForm(prefix=f'd{d.pk}', initial={
        'yil': d.donem.baslangic_yili, 'donem_turu': d.donem.donem, 'durum': d.durum, 'harf_notu': d.harf_notu,
    })) for d in denemeler]
    return render(request, 'takip/kalem_detay.html', {
        'kalem': kalem, 'ogrenci': kalem.ogrenci, 'form': form, 'satirlar': satirlar,
        'secmeli_form': SecmeliAtaForm(kalem=kalem) if kalem.yuva_mu else None,
    }, status=400 if form.errors else 200)


@require_POST
@rol_gerekli(KOORD)
def deneme_duzelt(request, pk):
    deneme = get_object_or_404(DersDenemesi, pk=pk)
    form = DenemeDuzeltForm(request.POST, prefix=f'd{deneme.pk}')
    if not form.is_valid():
        messages.error(request, _form_hatalari(form))
        return redirect('kalem_detay', pk=deneme.liste_kalemi_id)
    v = form.cleaned_data
    try:
        with transaction.atomic():
            donem = services.donem_bul_veya_ekle(request.user, v['yil'], v['donem_turu'])
            services.deneme_duzelt(request.user, deneme, v['gerekce'].strip(),
                                   donem=donem, durum=v['durum'], harf_notu=v['harf_notu'])
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, 'Kayıt düzeltildi; eski ve yeni değer işlem geçmişine yazıldı.')
    return redirect('kalem_detay', pk=deneme.liste_kalemi_id)


@require_POST
@rol_gerekli(KOORD)
def deneme_iptal(request, pk):
    deneme = get_object_or_404(DersDenemesi, pk=pk)
    try:
        services.deneme_iptal(request.user, deneme, request.POST.get('gerekce', '').strip())
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, 'Kayıt iptal edildi (silinmedi, iptal durumuyla kalır).')
    return redirect('kalem_detay', pk=deneme.liste_kalemi_id)


@require_POST
@rol_gerekli(KOORD)
def listeden_cikar(request, pk):
    kalem = get_object_or_404(OgrenciDers, pk=pk)
    try:
        services.listeden_ders_cikar(request.user, kalem, request.POST.get('gerekce', '').strip())
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
        return redirect('kalem_detay', pk=kalem.pk)
    messages.success(request, f'{kalem.ders} ders listesinden çıkarıldı.')
    return redirect('ogrenci_detay', pk=kalem.ogrenci_id)


# ---------------------------------------------------------------------------
# Dönem sonu not girişi (öğrenci) ve not onayı (koordinatör)
# ---------------------------------------------------------------------------

@rol_gerekli(OGRENCI)
def not_girisi(request):
    """Öğrenci, onaylı 'alındı' derslerinin notunu dönem dönem girer.

    Her dönem ayrı formdur; dönemin ÇAP/YDP not belgesi yüklenmemişse gönderilemez.
    Alan adları: harf_<deneme no>, durum_<deneme no>. Boş bırakılan satır gönderilmez.
    """
    try:
        ogrenci = request.user.ogrenci
    except Ogrenci.DoesNotExist:
        raise Http404('Bu hesaba bağlı öğrenci kaydı yok.')

    gruplar = {}
    for deneme in services.not_girilebilir_denemeler(ogrenci):
        gruplar.setdefault(deneme.donem, []).append(deneme)

    if request.method == 'POST':
        donem_id = request.POST.get('donem')
        denemeler = next((g for d, g in gruplar.items() if str(d.pk) == donem_id), [])
        girisler, eksik = [], []
        for d in denemeler:
            harf, durum = request.POST.get(f'harf_{d.pk}', ''), request.POST.get(f'durum_{d.pk}', '')
            if harf and durum:
                girisler.append((d, harf, durum))
            elif harf or durum:
                eksik.append(d.liste_kalemi.ders.kod)
        try:
            if eksik:
                raise services.IslemHatasi(f'{", ".join(eksik)}: harf notu ve Geçti/Kaldı birlikte seçilmelidir.')
            kayitlar = services.not_gir(request.user, girisler)
        except services.IslemHatasi as hata:
            messages.error(request, str(hata))
        else:
            messages.success(request, f'{len(kayitlar)} dersin notu onaya gönderildi.')
        return redirect('not_girisi')

    donemler = [{
        'donem': donem, 'denemeler': denemeler, 'transkript': services.donem_transkripti(ogrenci, donem),
    } for donem, denemeler in gruplar.items()]
    gecmis = (NotGirisi.objects.filter(deneme__liste_kalemi__ogrenci=ogrenci)
              .select_related('deneme__donem', 'deneme__liste_kalemi__ders').order_by('-olusturulma'))
    return render(request, 'takip/not_girisi.html', {
        'donemler': donemler, 'gecmis': gecmis, 'harf_notlari': HarfNotu.choices,
        'transkript_turu': BelgeTuru.TRANSKRIPT,
    })


@require_POST
@rol_gerekli(KOORD)
def not_onayla(request, pk):
    giris = get_object_or_404(NotGirisi, pk=pk)
    try:
        services.not_onayla(request.user, giris)
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{giris.deneme.liste_kalemi}: {giris.harf_notu} onaylandı.')
    return redirect('onay_bekleyenler')


@require_POST
@rol_gerekli(KOORD)
def not_reddet(request, pk):
    giris = get_object_or_404(NotGirisi, pk=pk)
    try:
        services.not_reddet(request.user, giris, request.POST.get('gerekce', '').strip())
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{giris.deneme.liste_kalemi}: not girişi reddedildi.')
    return redirect('onay_bekleyenler')


# ---------------------------------------------------------------------------
# Kural uyarıları ve koordinatör kararı
# ---------------------------------------------------------------------------

SEVIYE_SIRASI = Case(*(When(seviye=s, then=Value(i)) for i, s in enumerate(
    [UyariSeviyesi.KRITIK, UyariSeviyesi.UYARI, UyariSeviyesi.BILGI])), output_field=IntegerField())


def _uyari_baglami(ogrenci):
    uyarilar = ogrenci.uyarilar.annotate(sira=SEVIYE_SIRASI).order_by('sira', '-olusturulma')
    return {
        'acik_uyarilar': [u for u in uyarilar if u.acik],
        'kapali_uyarilar': [u for u in uyarilar if not u.acik],
        'program_ortalamasi': kurallar.ogrenci_program_ortalamasi(ogrenci),
    }


@rol_gerekli(KOORD, BASKAN)
def uyarilar(request):
    """Tüm öğrencilerin açık kural uyarıları; kritik olanlar en üstte."""
    acik = (KuralUyarisi.objects.filter(kapanma_tarihi__isnull=True).select_related('ogrenci')
            .annotate(sira=SEVIYE_SIRASI).order_by('sira', 'ogrenci__ogrenci_no'))
    return render(request, 'takip/uyarilar.html', {'uyarilar': acik})


@require_POST
@rol_gerekli(KOORD)
def kurallari_kontrol_et(request):
    """Kuralları şimdi kontrol eder: formda öğrenci varsa yalnızca onu, yoksa tüm öğrencileri.

    Tarihe bağlı kurallar (ders almama, azami süre) veri değişmeden de sonuç değiştirebilir.
    """
    if request.POST.get('ogrenci'):
        ogrenci = get_object_or_404(Ogrenci, pk=request.POST['ogrenci'])
        services.kurallari_kontrol_et(ogrenci)
        messages.success(request, 'Öğrenci güncel kural ayarlarıyla kontrol edildi.')
        return redirect('ogrenci_detay', pk=ogrenci.pk)
    sayi = services.tum_ogrencileri_kontrol_et()
    messages.success(request, f'{sayi} öğrenci güncel kural ayarlarıyla kontrol edildi.')
    return redirect('uyarilar')


@require_POST
@rol_gerekli(KOORD)
def karar_ver(request, pk):
    ogrenci = get_object_or_404(Ogrenci, pk=pk)
    form = KararForm(request.POST, ogrenci=ogrenci, secenekler=services.KARARLAR[ogrenci.program_turu])
    if form.is_valid():
        try:
            services.kayit_durumu_degistir(request.user, ogrenci, form.cleaned_data['yeni_durum'],
                                           form.cleaned_data['gerekce'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'Karar kaydedildi: {ogrenci.get_kayit_durumu_display()}.')
            return redirect('ogrenci_detay', pk=ogrenci.pk)
    return _ogrenci_detay_sayfasi(request, ogrenci, karar_form=form)


# ---------------------------------------------------------------------------
# Kural ayarları (koordinatör değiştirir, bölüm başkanı görür)
# ---------------------------------------------------------------------------

@rol_gerekli(KOORD, BASKAN)
def kural_ayarlari(request):
    """Her kuralın güncel değeri ve eski sürümleri. Eski sürümler hiç değişmez."""
    gruplar = {}
    for ayar in KuralAyari.objects.select_related('olusturan'):  # program, anahtar, -sürüm sıralı
        gruplar.setdefault(ayar.anahtar, []).append(ayar)
    kurallar = [{'guncel': s[0], 'eskiler': s[1:],
                 'form': KuralAyariForm(prefix=s[0].anahtar, initial={'madde': s[0].madde})}
                for s in gruplar.values()]
    return render(request, 'takip/kural_ayarlari.html', {'kurallar': kurallar})


@require_POST
@rol_gerekli(KOORD)
def kural_guncelle(request, anahtar):
    guncel = KuralAyari.guncel(anahtar)
    if guncel is None:
        raise Http404('Böyle bir kural yok.')
    form = KuralAyariForm(request.POST, prefix=anahtar)
    if not form.is_valid():
        messages.error(request, _form_hatalari(form))
        return redirect('kural_ayarlari')
    v = form.cleaned_data
    try:
        ayar = services.kural_ayari_belirle(
            request.user, anahtar, guncel.program_turu, v['deger'], guncel.aciklama, v['madde'], v['dayanak'],
        )
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
        return redirect('kural_ayarlari')
    if ayar.pk == guncel.pk:
        messages.info(request, 'Değer ve madde aynı; yeni sürüm oluşturulmadı.')
    else:
        messages.success(request, f'“{ayar.aciklama}” = {ayar.deger} (sürüm {ayar.surum}) kaydedildi. '
                                  f'Eski sürüm ve geçmiş kontroller korunuyor; öğrenciler yeni değerle kontrol edildi.')
    return redirect('kural_ayarlari')


@rol_gerekli(KOORD)
def ogrenci_ekle(request):
    form = OgrenciEkleForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        v = form.cleaned_data
        try:
            donem = services.donem_bul_veya_ekle(request.user, v['kabul_yili'], v['kabul_donemi'])
            ogrenci, sifre = services.ogrenci_ekle(
                request.user,
                ogrenci_no=v['ogrenci_no'], ad=v['ad'], soyad=v['soyad'], okul_eposta=v['okul_eposta'],
                program_turu=v['program_turu'], ana_dal_bolumu=v['ana_dal_bolumu'],
                protokol=v['protokol'], kabul_donemi=donem,
            )
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            # Geçici şifre yalnızca bu sayfada bir kez gösterilir; oturuma/mesaja yazılmaz.
            return render(request, 'takip/ogrenci_eklendi.html', {'ogrenci': ogrenci, 'sifre': sifre})
    return render(request, 'takip/ogrenci_ekle.html', {'form': form})


# ---------------------------------------------------------------------------
# Öğrencinin kendi sayfası
# ---------------------------------------------------------------------------

@rol_gerekli(OGRENCI)
def benim(request):
    """URL'de öğrenci numarası yok: öğrenci yalnızca oturumdaki kendi kaydını görür."""
    try:
        ogrenci = request.user.ogrenci
    except Ogrenci.DoesNotExist:
        raise Http404('Bu hesaba bağlı öğrenci kaydı yok.')
    baglam = _ders_listesi_baglami(ogrenci)
    baglam.pop('gano_kayitlari')  # GANO kaynak notları koordinatöre aittir
    baglam.update(_uyari_baglami(ogrenci))
    return render(request, 'takip/benim.html', baglam)


# ---------------------------------------------------------------------------
# Ders kataloğu (koordinatör)
# ---------------------------------------------------------------------------

@rol_gerekli(KOORD)
def ders_katalogu(request):
    form = DersForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        v = form.cleaned_data
        try:
            ders = services.katalog_dersi_ekle(request.user, v['kod'], v['ad'], v['akts'], v['tur'], v['havuz'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'{ders} kataloğa eklendi.')
            return redirect('ders_katalogu')
    dersler = Ders.objects.select_related('havuz').order_by('-aktif', 'kod')
    return render(request, 'takip/ders_katalogu.html', {'form': form, 'dersler': dersler})


@rol_gerekli(KOORD)
def ders_duzenle(request, pk):
    ders = get_object_or_404(Ders, pk=pk)
    baslangic = {'kod': ders.kod, 'ad': ders.ad, 'akts': ders.akts, 'tur': ders.tur, 'havuz': ders.havuz}
    form = DersForm(request.POST or None, initial=baslangic, kod_degistirilemez=True)
    if request.method == 'POST' and form.is_valid():
        v = form.cleaned_data
        try:
            services.katalog_dersi_guncelle(request.user, ders, v['ad'], v['akts'], v['tur'], v['havuz'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'{ders} güncellendi.')
            return redirect('ders_katalogu')
    return render(request, 'takip/ders_duzenle.html', {'form': form, 'ders': ders})


@require_POST
@rol_gerekli(KOORD)
def ders_aktiflik(request, pk):
    ders = get_object_or_404(Ders, pk=pk)
    aktif = request.POST.get('aktif') == '1'
    services.katalog_dersi_aktiflik(request.user, ders, aktif)
    messages.success(request, f'{ders} {"aktifleştirildi" if aktif else "pasife alındı"}.')
    return redirect('ders_katalogu')


# ---------------------------------------------------------------------------
# İşlem geçmişi (koordinatör + bölüm başkanı)
# ---------------------------------------------------------------------------

@rol_gerekli(KOORD, BASKAN)
def islem_gecmisi(request):
    kayitlar = IslemKaydi.objects.select_related('kullanici')
    sayfa = Paginator(kayitlar, 50).get_page(request.GET.get('sayfa'))
    return render(request, 'takip/islem_gecmisi.html', {'sayfa': sayfa})


# ---------------------------------------------------------------------------
# Onay bekleyen ders kayıtları (koordinatör)
# ---------------------------------------------------------------------------

@rol_gerekli(KOORD)
def onay_bekleyenler(request):
    """Öğrencilerin girdiği, onay bekleyen ders denemeleri. En eski kayıt en üstte."""
    denemeler = (
        DersDenemesi.objects.filter(onay_durumu=OnayDurumu.BEKLIYOR)
        .select_related('liste_kalemi__ogrenci', 'liste_kalemi__ders', 'donem', 'giren')
        .order_by('olusturulma')
    )
    notlar = (
        NotGirisi.objects.filter(onay_durumu=OnayDurumu.BEKLIYOR)
        .select_related('deneme__liste_kalemi__ogrenci', 'deneme__liste_kalemi__ders', 'deneme__donem', 'transkript')
        .order_by('olusturulma')
    )
    return render(request, 'takip/onay_bekleyenler.html', {'denemeler': denemeler, 'notlar': notlar})


@require_POST
@rol_gerekli(KOORD)
def deneme_onayla(request, pk):
    deneme = get_object_or_404(DersDenemesi, pk=pk)
    try:
        services.deneme_onayla(request.user, deneme)
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{deneme.liste_kalemi} ({deneme.donem}) onaylandı.')
    return redirect('onay_bekleyenler')


@require_POST
@rol_gerekli(KOORD)
def deneme_reddet(request, pk):
    deneme = get_object_or_404(DersDenemesi, pk=pk)
    try:
        services.deneme_reddet(request.user, deneme, request.POST.get('gerekce', '').strip())
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{deneme.liste_kalemi} ({deneme.donem}) reddedildi.')
    return redirect('onay_bekleyenler')


# ---------------------------------------------------------------------------
# Öğrencinin ders seçimi ve ders talepleri
# ---------------------------------------------------------------------------

@rol_gerekli(OGRENCI)
def ders_sec(request):
    """Öğrenci ders listesinden dönemlik ders seçer; listesinde olmayan ders için talep gönderir.

    Sayfada iki form var; hangisinin gönderildiğini gizli 'islem' alanı belirler.
    """
    try:
        ogrenci = request.user.ogrenci
    except Ogrenci.DoesNotExist:
        raise Http404('Bu hesaba bağlı öğrenci kaydı yok.')

    donemler = services.secilebilir_donemler()
    islem = request.POST.get('islem') if request.method == 'POST' else None
    secim_formu = DersSecForm(request.POST if islem == 'sec' else None, ogrenci=ogrenci, donemler=donemler)
    talep_formu = TalepForm(request.POST if islem == 'talep' else None, ogrenci=ogrenci)

    if islem == 'sec' and secim_formu.is_valid():
        yil, tur = secim_formu.secilen_donem()
        kalemler = list(secim_formu.cleaned_data['kalemler'])
        try:
            services.ders_sec(request.user, kalemler, yil, tur)
        except services.IslemHatasi as hata:
            secim_formu.add_error(None, str(hata))
        else:
            messages.success(request, f'{len(kalemler)} ders seçildi; koordinatör onayı bekleniyor.')
            return redirect('ders_sec')

    if islem == 'talep' and talep_formu.is_valid():
        v = talep_formu.cleaned_data
        try:
            services.talep_gonder(request.user, v['aciklama'], ders=v['ders'], istenen_ders=v['istenen_ders'])
        except services.IslemHatasi as hata:
            talep_formu.add_error(None, str(hata))
        else:
            messages.success(request, 'Ders talebiniz koordinatöre gönderildi.')
            return redirect('ders_sec')

    return render(request, 'takip/ders_sec.html', {
        'ogrenci': ogrenci,
        'secim_formu': secim_formu,
        'talep_formu': talep_formu,
        'talepler': ogrenci.ders_talepleri.select_related('ders', 'eklenen_kalem__ders'),
    })


@rol_gerekli(KOORD)
def talepler(request):
    """Öğrencilerin ders talepleri. Bekleyenler en üstte, en eski önce."""
    tum = DersTalebi.objects.select_related('ogrenci', 'ders', 'yanitlayan')
    return render(request, 'takip/talepler.html', {
        'bekleyenler': tum.filter(durum=TalepDurumu.BEKLIYOR).order_by('olusturulma'),
        'yanitlananlar': tum.exclude(durum=TalepDurumu.BEKLIYOR).order_by('-yanit_tarihi')[:50],
        'dersler': Ders.objects.filter(aktif=True).order_by('kod'),
    })


@require_POST
@rol_gerekli(KOORD)
def talep_kabul(request, pk):
    talep = get_object_or_404(DersTalebi, pk=pk)
    ders = Ders.objects.filter(pk=request.POST.get('ders') or None).first()
    try:
        services.talep_kabul(request.user, talep, ders, request.POST.get('yanit', ''))
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'Talep kabul edildi; {ders.kod} {talep.ogrenci.ad_soyad} listesine eklendi.')
    return redirect('talepler')


@require_POST
@rol_gerekli(KOORD)
def talep_reddet(request, pk):
    talep = get_object_or_404(DersTalebi, pk=pk)
    try:
        services.talep_reddet(request.user, talep, request.POST.get('gerekce', '').strip())
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{talep.ogrenci.ad_soyad} adlı öğrencinin talebi reddedildi.')
    return redirect('talepler')


# ---------------------------------------------------------------------------
# Belgeler
# ---------------------------------------------------------------------------

@rol_gerekli(OGRENCI)
def belgelerim(request):
    """Öğrenci belge yükler ve kendi belgelerini (tüm sürümleriyle) görür."""
    try:
        ogrenci = request.user.ogrenci
    except Ogrenci.DoesNotExist:
        raise Http404('Bu hesaba bağlı öğrenci kaydı yok.')

    # Not girişi sayfasındaki "transkript yükle" bağlantısı türü ve dönemi önceden seçer.
    form = BelgeYukleForm(request.POST or None, request.FILES or None,
                          donemler=services.belge_donemleri(ogrenci),
                          initial={'tur': request.GET.get('tur'), 'donem': request.GET.get('donem')})
    if request.method == 'POST' and form.is_valid():
        v = form.cleaned_data
        try:
            belge = services.belge_yukle(request.user, v['tur'], v['dosya'], v['donem'], v['aciklama'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'{belge.get_tur_display()} yüklendi; koordinatör onayı bekleniyor.')
            return redirect('belgelerim')

    return render(request, 'takip/belgelerim.html', {
        'form': form, 'belgeler': ogrenci.belgeler.select_related('donem'),
        'istekler': ogrenci.belge_istekleri.select_related('donem', 'belge'), 'yanit_form': IstekYanitForm(),
    })


@require_POST
@rol_gerekli(OGRENCI)
def istek_yanitla(request, pk):
    """Öğrenci koordinatörün ek belge isteğine dosya yükler. Başkasının isteği 404 döner."""
    istek = get_object_or_404(BelgeIstegi, pk=pk, ogrenci__kullanici=request.user)
    form = IstekYanitForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, _form_hatalari(form))
        return redirect('belgelerim')
    try:
        services.belge_yukle(request.user, istek.tur, form.cleaned_data['dosya'], istek=istek)
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{istek.get_tur_display()} yüklendi; koordinatör onayı bekleniyor.')
    return redirect('belgelerim')


# ---------------------------------------------------------------------------
# Koordinatörün öğrenci kartından belge yüklemesi ve ek belge isteği
# ---------------------------------------------------------------------------

@require_POST
@rol_gerekli(KOORD)
def koordinator_belge_yukle(request, pk):
    ogrenci = get_object_or_404(Ogrenci, pk=pk)
    form = KoordinatorBelgeForm(request.POST, request.FILES, donemler=services.belge_donemleri(ogrenci))
    if form.is_valid():
        v = form.cleaned_data
        try:
            belge = services.belge_yukle(request.user, v['tur'], v['dosya'], v['donem'], v['aciklama'],
                                         ogrenci=ogrenci)
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, f'{belge.get_tur_display()} öğrencinin kartına eklendi.')
            return redirect('ogrenci_detay', pk=ogrenci.pk)
    return _ogrenci_detay_sayfasi(request, ogrenci, belge_form=form)


@require_POST
@rol_gerekli(KOORD)
def belge_iste(request, pk):
    ogrenci = get_object_or_404(Ogrenci, pk=pk)
    form = BelgeIstegiForm(request.POST, donemler=services.belge_donemleri(ogrenci))
    if form.is_valid():
        v = form.cleaned_data
        try:
            services.belge_iste(request.user, ogrenci, v['tur'], v['aciklama'], v['donem'])
        except services.IslemHatasi as hata:
            form.add_error(None, str(hata))
        else:
            messages.success(request, 'Ek belge istendi; istek öğrencinin yazışmasına da eklendi.')
            return redirect('ogrenci_detay', pk=ogrenci.pk)
    return _ogrenci_detay_sayfasi(request, ogrenci, istek_form=form)


# ---------------------------------------------------------------------------
# Mesajlaşma
# ---------------------------------------------------------------------------

def _yazisma_baglami(request, ogrenci, form):
    return {
        'ogrenci': ogrenci, 'form': form,
        'mesajlar': ogrenci.mesajlar.select_related('gonderen', 'istek__belge', 'istek__donem'),
        'yazabilir': request.user.rol in (KOORD, OGRENCI),
    }


def _mesaj_formunu_isle(request, form, **kwargs):
    """Geçerli formu gönderir. Dönüş: gönderildiyse True; hata forma eklenir."""
    if not form.is_valid():
        return False
    try:
        services.mesaj_gonder(request.user, form.cleaned_data['metin'], form.cleaned_data['ek'], **kwargs)
    except services.IslemHatasi as hata:
        form.add_error(None, str(hata))
        return False
    messages.success(request, 'Mesaj gönderildi.')
    return True


@rol_gerekli(KOORD, BASKAN)
def mesajlar(request):
    """Öğrencilere göre yazışmalar; okunmamışı olan ve son yazışılan en üstte."""
    ogrenciler = (
        Ogrenci.objects.annotate(
            son_mesaj=Max('mesajlar__olusturulma'), mesaj_sayisi=Count('mesajlar'),
            okunmamis=Count('mesajlar', filter=Q(mesajlar__okunma_tarihi__isnull=True,
                                                 mesajlar__gonderen__rol=OGRENCI)),
        ).order_by('-okunmamis', F('son_mesaj').desc(nulls_last=True), 'ogrenci_no')
    )
    return render(request, 'takip/mesajlar.html', {'ogrenciler': ogrenciler})


@rol_gerekli(KOORD, BASKAN)
def yazisma(request, pk):
    """Koordinatör yazar; bölüm başkanı yalnızca okur (okundu bilgisini de değiştirmez)."""
    ogrenci = get_object_or_404(Ogrenci, pk=pk)
    form = MesajForm(request.POST or None, request.FILES or None)
    if request.method == 'POST':
        if request.user.rol != KOORD:
            raise PermissionDenied
        if _mesaj_formunu_isle(request, form, ogrenci=ogrenci):
            return redirect('yazisma', pk=ogrenci.pk)
    elif request.user.rol == KOORD:
        services.mesajlari_okundu_isaretle(request.user, ogrenci)
    return render(request, 'takip/yazisma.html', _yazisma_baglami(request, ogrenci, form),
                  status=400 if form.errors else 200)


@rol_gerekli(OGRENCI)
def benim_mesajlarim(request):
    try:
        ogrenci = request.user.ogrenci
    except Ogrenci.DoesNotExist:
        raise Http404('Bu hesaba bağlı öğrenci kaydı yok.')
    form = MesajForm(request.POST or None, request.FILES or None)
    if request.method == 'POST':
        if _mesaj_formunu_isle(request, form):
            return redirect('benim_mesajlarim')
    else:
        services.mesajlari_okundu_isaretle(request.user, ogrenci)
    return render(request, 'takip/yazisma.html', _yazisma_baglami(request, ogrenci, form),
                  status=400 if form.errors else 200)


@rol_gerekli(KOORD, BASKAN, OGRENCI)
def mesaj_eki(request, pk):
    """Mesaj ekini yetki kontrolüyle sunar. Öğrenci yalnızca kendi yazışmasındaki eki açabilir."""
    mesaj = get_object_or_404(Mesaj.objects.select_related('ogrenci'), pk=pk)
    if request.user.ogrenci_mi and mesaj.ogrenci.kullanici_id != request.user.pk:
        raise PermissionDenied
    if not mesaj.ek_yolu:
        raise Http404('Bu mesajın eki yok.')
    try:
        dosya = services.belge_deposu().open(mesaj.ek_yolu, 'rb')
    except FileNotFoundError:
        raise Http404('Ek dosyası bulunamadı.')
    cevap = FileResponse(dosya, content_type=mesaj.ek_mime, filename=mesaj.ek_adi)
    cevap['Cache-Control'] = 'private, no-store'
    return cevap


@rol_gerekli(KOORD)
def belgeler(request):
    """Onay bekleyen belgeler (en eski önce) ve son incelenenler."""
    tum = Belge.objects.select_related('ogrenci', 'donem', 'inceleyen')
    return render(request, 'takip/belgeler.html', {
        'bekleyenler': tum.filter(durum=BelgeDurumu.BEKLIYOR).order_by('olusturulma'),
        'incelenenler': tum.exclude(durum=BelgeDurumu.BEKLIYOR).order_by('-inceleme_tarihi')[:50],
    })


@require_POST
@rol_gerekli(KOORD)
def belge_onayla(request, pk):
    belge = get_object_or_404(Belge, pk=pk)
    try:
        services.belge_onayla(request.user, belge)
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{belge} onaylandı.')
    return redirect('belgeler')


@require_POST
@rol_gerekli(KOORD)
def belge_reddet(request, pk):
    belge = get_object_or_404(Belge, pk=pk)
    try:
        services.belge_reddet(request.user, belge, request.POST.get('gerekce', '').strip())
    except services.IslemHatasi as hata:
        messages.error(request, str(hata))
    else:
        messages.success(request, f'{belge} reddedildi.')
    return redirect('belgeler')


@rol_gerekli(KOORD, BASKAN, OGRENCI)
def belge_dosyasi(request, pk):
    """Belge dosyasını yetki kontrolüyle sunar. Öğrenci yalnızca kendi belgesini açabilir."""
    belge = get_object_or_404(Belge.objects.select_related('ogrenci'), pk=pk)
    if request.user.ogrenci_mi and belge.ogrenci.kullanici_id != request.user.pk:
        raise PermissionDenied
    try:
        dosya = services.belge_deposu().open(belge.dosya_yolu, 'rb')
    except FileNotFoundError:
        raise Http404('Belge dosyası bulunamadı.')
    cevap = FileResponse(dosya, content_type=belge.mime_turu, filename=belge.orijinal_ad)
    cevap['Cache-Control'] = 'private, no-store'
    return cevap


# ---------------------------------------------------------------------------
# Form çıktıları (FORM01 Ders Kayıt Formu, Kabul ve Ders Protokol Formu)
# ---------------------------------------------------------------------------

# Bölümün resmî bilgileri (formlardaki "ÇİFT ANADAL / YAN DAL" tarafı). Sistem yalnızca bu bölüm içindir.
PROGRAM_FAKULTESI = 'Teknoloji Fakültesi'
PROGRAM_BOLUMU = 'Bilgisayar Mühendisliği'

FORM_BASLIKLARI = {
    ProgramTuru.CAP: {
        'ders_kayit': 'ÇİFT ANADAL DERS KAYIT FORMU', 'protokol': 'ÇİFT ANADAL KABUL ve DERS PROTOKOL FORMU',
        'program': 'ÇİFT ANADAL', 'koordinator': 'Çift Anadal Koordinatörü',
        'baskan': 'Çift Anadal Bölüm/Anabilim Dalı Başkanı',
    },
    ProgramTuru.YDP: {
        'ders_kayit': 'YAN DAL DERS KAYIT FORMU', 'protokol': 'YAN DAL KABUL ve DERS PROTOKOL FORMU',
        'program': 'YAN DAL', 'koordinator': 'Yan Dal Koordinatörü',
        'baskan': 'Yan Dal Bölüm/Ana Bilim Dalı Başkanı',
    },
}


def _form_ogrencisi(request, pk):
    """Formu açılacak öğrenci. Öğrenci yalnızca kendi formunu açar; koordinatör ve başkan herkesinkini."""
    ogrenci = get_object_or_404(Ogrenci.objects.select_related('protokol', 'kabul_donemi'), pk=pk)
    if request.user.rol == OGRENCI and ogrenci.kullanici_id != request.user.pk:
        raise PermissionDenied
    return ogrenci


def _form_denemeleri(ogrenci):
    """Ders kayıt formuna girecek kayıtlar: listedeki derslerin iptal/ret edilmemiş, muaf olmayan denemeleri."""
    return (DersDenemesi.objects
            .filter(liste_kalemi__ogrenci=ogrenci, liste_kalemi__listede=True)
            .exclude(onay_durumu__in=[OnayDurumu.IPTAL, OnayDurumu.REDDEDILDI])
            .exclude(durum=DenemeDurumu.MUAF))


def form_donemleri(ogrenci):
    """Ders kayıt formu çıkarılabilecek dönemler (en yeni önce)."""
    donemler = AkademikDonem.objects.filter(pk__in=_form_denemeleri(ogrenci).values('donem'))
    return sorted(donemler, key=lambda d: d.sira, reverse=True)


@rol_gerekli(KOORD, BASKAN, OGRENCI)
def form_ders_kayit(request, pk, donem_pk):
    """FORM01: öğrencinin bir dönemde aldığı/planladığı dersler, imza alanlarıyla yazdırılabilir form."""
    ogrenci = _form_ogrencisi(request, pk)
    donem = get_object_or_404(AkademikDonem, pk=donem_pk)
    denemeler = (_form_denemeleri(ogrenci).filter(donem=donem)
                 .select_related('liste_kalemi__ders', 'liste_kalemi__secilen_ders')
                 .order_by('liste_kalemi__ders__kod'))
    if not denemeler:
        raise Http404('Bu dönem için ders kaydı yok.')
    return render(request, 'takip/form_ders_kayit.html', {
        'ogrenci': ogrenci, 'donem': donem, 'denemeler': denemeler,
        'toplam_akts': sum(d.liste_kalemi.gorunen_ders.akts for d in denemeler),
        'bos_satirlar': range(max(0, 14 - len(denemeler))),
        'baslik': FORM_BASLIKLARI[ogrenci.program_turu],
        'fakulte': PROGRAM_FAKULTESI, 'bolum': PROGRAM_BOLUMU,
        'bekleyen_var': any(d.onay_durumu == OnayDurumu.BEKLIYOR for d in denemeler),
    })


@rol_gerekli(KOORD, BASKAN, OGRENCI)
def form_protokol(request, pk):
    """Kabul ve ders protokol formu: öğrencinin güncel ders listesi ve protokol dipnotları."""
    ogrenci = _form_ogrencisi(request, pk)
    kalemler = list(ogrenci.ders_listesi.filter(listede=True).select_related('ders', 'secilen_ders')
                    .order_by('yariyil', 'ders__kod'))
    dipnotlar = list(ogrenci.protokol.dipnotlar.select_related('muaf_ders'))
    isaret = {}
    for d in dipnotlar:
        isaret.setdefault(d.muaf_ders_id, []).append(d.no)
    for k in kalemler:
        k.dipnot_nolari = isaret.get(k.gorunen_ders.pk, [])
    return render(request, 'takip/form_protokol.html', {
        'ogrenci': ogrenci, 'kalemler': kalemler, 'dipnotlar': dipnotlar,
        'toplam_akts': sum(k.ders.akts for k in kalemler),
        'baslik': FORM_BASLIKLARI[ogrenci.program_turu],
        'fakulte': PROGRAM_FAKULTESI, 'bolum': PROGRAM_BOLUMU,
    })


# ---------------------------------------------------------------------------
# CSV ile toplu aktarım (koordinatör)
# ---------------------------------------------------------------------------

CSV_OTURUM_ANAHTARI = 'csv_aktarim'


@rol_gerekli(KOORD)
def csv_aktar(request):
    """1) Dosya yüklenir ve önizlenir (hiçbir şey kaydedilmez). 2) Koordinatör onaylarsa aynı dosya aktarılır.

    Önizlenen dosya oturumda tutulur; onay adımında yeniden yüklenmesi gerekmez.
    """
    baglam = {'turler': csv_aktarim.TURLER}
    if request.method == 'POST' and request.POST.get('islem') == 'onizle':
        tur = request.POST.get('tur')
        dosya = request.FILES.get('dosya')
        if tur not in csv_aktarim.TURLER or dosya is None:
            messages.error(request, 'Aktarım türünü seçip bir CSV dosyası yükleyin.')
            return redirect('csv_aktar')
        try:
            icerik = dosya.read(csv_aktarim.AZAMI_BOYUT + 1)
            satirlar = csv_aktarim.oku(icerik, tur)
        except csv_aktarim.CsvHatasi as hata:
            messages.error(request, str(hata))
            return redirect('csv_aktar')
        sonuc = csv_aktarim.aktar(request.user, tur, satirlar, uygula=False)
        request.session[CSV_OTURUM_ANAHTARI] = {
            'tur': tur, 'ad': dosya.name[:200], 'icerik': icerik.decode('latin-1'),
        }
        baglam.update({'sonuc': sonuc, 'tur': tur, 'tur_adi': csv_aktarim.TURLER[tur]['ad'], 'dosya_adi': dosya.name})
        return render(request, 'takip/csv_aktar.html', baglam)

    if request.method == 'POST' and request.POST.get('islem') == 'uygula':
        bekleyen = request.session.pop(CSV_OTURUM_ANAHTARI, None)
        if not bekleyen:
            messages.error(request, 'Önizlenmiş dosya bulunamadı; dosyayı yeniden yükleyin.')
            return redirect('csv_aktar')
        try:
            satirlar = csv_aktarim.oku(bekleyen['icerik'].encode('latin-1'), bekleyen['tur'])
        except csv_aktarim.CsvHatasi as hata:
            messages.error(request, str(hata))
            return redirect('csv_aktar')
        sonuc = csv_aktarim.aktar(request.user, bekleyen['tur'], satirlar, uygula=True, dosya_adi=bekleyen['ad'])
        if sonuc.uygulandi:
            messages.success(request, f'{sonuc.basarili_sayisi} satır aktarıldı ve işlem geçmişine yazıldı.')
        else:
            messages.error(request, 'Aktarım yapılmadı: dosyada hatalı satır var.')
        baglam.update({'sonuc': sonuc, 'tur': bekleyen['tur'], 'tur_adi': csv_aktarim.TURLER[bekleyen['tur']]['ad'],
                       'dosya_adi': bekleyen['ad']})
        return render(request, 'takip/csv_aktar.html', baglam)

    return render(request, 'takip/csv_aktar.html', baglam)


@rol_gerekli(KOORD)
def csv_ornek(request, tur):
    if tur not in csv_aktarim.TURLER:
        raise Http404
    yanit = HttpResponse(csv_aktarim.ornek_dosya(tur), content_type='text/csv; charset=utf-8')
    yanit['Content-Disposition'] = f'attachment; filename="ornek_{tur}.csv"'
    return yanit
