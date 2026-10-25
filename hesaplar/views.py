from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy

from takip.services import islem_kaydet


class SifreDegistir(auth_views.PasswordChangeView):
    """Giriş yapmış her kullanıcı kendi şifresini değiştirir (eski şifre sorulur).

    Oturum açık kalır (update_session_auth_hash). Değişiklik işlem kaydına yazılır,
    şifrenin kendisi yazılmaz. KORUNAN_HESAPLAR'daki ortak demo hesaplarında form kapalıdır.
    """

    template_name = 'registration/sifre_degistir.html'
    success_url = reverse_lazy('ana_sayfa')

    def korunuyor(self):
        return self.request.user.get_username() in settings.KORUNAN_HESAPLAR

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['korunuyor'] = self.korunuyor()
        return context

    def post(self, request, *args, **kwargs):
        if self.korunuyor():
            messages.error(request, 'Bu ortak demo hesabının şifresi değiştirilemez.')
            return self.get(request, *args, **kwargs)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        yanit = super().form_valid(form)
        islem_kaydet(self.request.user, 'sifre_degistir', self.request.user)
        messages.success(self.request, 'Şifreniz değiştirildi.')
        return yanit
