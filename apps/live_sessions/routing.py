from django.urls import re_path

from .consumers import LiveConsumer


websocket_urlpatterns = [
    re_path(r"^ws/live/(?P<session_id>[0-9a-f-]{36})/(?P<audience>presenter|participant|stage)/$", LiveConsumer.as_asgi()),
]
