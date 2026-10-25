from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from hesaplar import views as hesap_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('giris/', auth_views.LoginView.as_view(redirect_authenticated_user=True), name='giris'),
    path('cikis/', auth_views.LogoutView.as_view(), name='cikis'),
    path('sifre/', hesap_views.SifreDegistir.as_view(), name='sifre_degistir'),
    path('', include('takip.urls')),
]
