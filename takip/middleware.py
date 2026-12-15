"""Uygulama genelinde çalışan ara katmanlar."""

from django.template.loader import render_to_string


class YontemHatasiSayfasi:
    """İzin verilmeyen yöntemle (ör. yalnızca POST kabul eden adrese GET) gelen isteğe
    boş sayfa yerine Türkçe açıklama döndürür.

    Django'nun `require_POST` dekoratörü 405 yanıtını içeriksiz verir; burada yalnızca
    gövdesi boş 405 yanıtları değiştirilir, durum kodu ve `Allow` başlığı korunur.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        yanit = self.get_response(request)
        if yanit.status_code == 405 and not yanit.content:
            yanit.content = render_to_string('405.html', request=request)
            yanit['Content-Type'] = 'text/html; charset=utf-8'
        return yanit
