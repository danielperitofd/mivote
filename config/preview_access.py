"""Fail-closed preview origin checks; cloudflared verifies signatures and audience."""
from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect
from functools import lru_cache
import jwt


@lru_cache(maxsize=4)
def _keys(issuer):
    return jwt.PyJWKClient(f"{issuer.rstrip('/')}/cdn-cgi/access/certs",
                           cache_jwk_set=True, lifespan=300, timeout=2)


def valid_access(token, host):
    """Validate signature, expiry, audience and the sole permitted owner."""
    if not token or len(token) > 8192:
        return False
    expected = {"mivote-dev.miroutepe.com.br": settings.MIVOTE_PREVIEW_ACCESS_AUD_DEV,
                "mivote-ceo.miroutepe.com.br": settings.MIVOTE_PREVIEW_ACCESS_AUD_CEO}.get(host)
    if not expected:
        return False
    try:
        signing_key = _keys(settings.MIVOTE_PREVIEW_ACCESS_ISSUER).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, signing_key.key, algorithms=["RS256"],
            audience=expected, issuer=settings.MIVOTE_PREVIEW_ACCESS_ISSUER,
            options={"require": ["exp", "iat", "iss", "aud", "email"]})
        return str(claims["email"]).lower() == settings.MIVOTE_PREVIEW_ACCESS_EMAIL
    except (jwt.PyJWTError, ValueError, TypeError, OSError):
        return False


class PreviewAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host().split(":", 1)[0].lower()
        token = request.META.get("HTTP_CF_ACCESS_JWT_ASSERTION", "")
        if not valid_access(token, host):
            return HttpResponse(status=403)
        return self.get_response(request)


class PreviewWebSocketAccess:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        host = headers.get(b"host", b"").decode("ascii", "ignore").split(":", 1)[0].lower()
        token = headers.get(b"cf-access-jwt-assertion", b"").decode("ascii", "ignore")
        if not token or len(token) > 8192:
            await send({"type": "websocket.close", "code": 4403})
            return
        from asgiref.sync import sync_to_async
        if not await sync_to_async(valid_access, thread_sensitive=False)(token, host):
            await send({"type": "websocket.close", "code": 4403})
            return
        await self.app(scope, receive, send)


class CeoHomeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/" and request.get_host().split(":", 1)[0].lower() == "mivote-ceo.miroutepe.com.br":
            return HttpResponseRedirect("/ceo/")
        return self.get_response(request)
