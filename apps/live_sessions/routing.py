from django.urls import re_path

from .consumers import LiveConsumer


websocket_urlpatterns = [
    # Caminho público específico: a exceção futura no Access não pode abranger
    # os sockets privados do apresentador e do telão em /ws/live/.
    re_path(r"^ws/participant/(?P<session_id>[0-9a-f-]{36})/$", LiveConsumer.as_asgi(), {"audience": "participant"}),
    re_path(r"^ws/live/(?P<session_id>[0-9a-f-]{36})/(?P<audience>presenter|stage)/$", LiveConsumer.as_asgi()),
]
