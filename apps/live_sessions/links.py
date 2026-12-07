"""Links e QR gerados de uma origem configurada, nunca do cabeçalho Host."""

import base64
from io import BytesIO
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse


def participation_base():
    value = getattr(settings, "MIVOTE_PARTICIPATION_BASE_URL", "")
    parsed = urlparse(value)
    if not value or parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
        raise ImproperlyConfigured("Configure MIVOTE_PARTICIPATION_BASE_URL com origem absoluta segura")
    if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1"):
        raise ImproperlyConfigured("Origem de participação remota exige HTTPS")
    if parsed.hostname not in settings.ALLOWED_HOSTS:
        raise ImproperlyConfigured("Origem de participação deve constar em ALLOWED_HOSTS")
    return value.rstrip("/")


def participation_link(live):
    return participation_base() + reverse("live_join", args=[live.pin])


def qr_svg_data_uri(url):
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError as exc:
        raise ImproperlyConfigured("Instale a dependência local qrcode para gerar QR") from exc
    code = qrcode.QRCode(box_size=5, border=2, image_factory=qrcode.image.svg.SvgPathImage)
    code.add_data(url)
    code.make(fit=True)
    output = BytesIO()
    code.make_image().save(output)
    return "data:image/svg+xml;base64," + base64.b64encode(output.getvalue()).decode("ascii")
