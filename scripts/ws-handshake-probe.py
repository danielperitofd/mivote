#!/usr/bin/env python3
"""Probe manual de WSS/WS com cookie informado sem eco; não altera dados."""

import argparse
import base64
from getpass import getpass
import hashlib
import json
import os
import socket
import ssl
from urllib.parse import urlsplit


def read_exact(sock, count):
    data = b""
    while len(data) < count:
        part = sock.recv(count - len(data))
        if not part:
            raise RuntimeError("Conexão encerrada antes da resposta")
        data += part
    return data


def receive_frame(sock):
    first, second = read_exact(sock, 2)
    length = second & 127
    if length == 126:
        length = int.from_bytes(read_exact(sock, 2), "big")
    elif length == 127:
        length = int.from_bytes(read_exact(sock, 8), "big")
    if length > 16384:
        raise RuntimeError("Frame maior que o limite do probe")
    mask = read_exact(sock, 4) if second & 128 else None
    payload = read_exact(sock, length)
    if mask:
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    if first & 15 == 8:
        raise RuntimeError("Servidor encerrou WebSocket")
    if first & 15 != 1:
        raise RuntimeError("Frame inesperado")
    return json.loads(payload)


def send_text(sock, value):
    payload = json.dumps(value).encode()
    mask = os.urandom(4)
    size = len(payload)
    header = bytes((0x81, 0x80 | size)) if size < 126 else bytes((0x81, 0x80 | 126)) + size.to_bytes(2, "big")
    sock.sendall(header + mask + bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload)))


def main():
    parser = argparse.ArgumentParser(description="Verifica handshake e snapshot de um WebSocket MiVote autorizado")
    parser.add_argument("url", help="ws://127.0.0.1/... ou wss://hostname/... do ambiente autorizado")
    parser.add_argument("--wait-event", action="store_true", help="aguarda uma notificação após ação em outro navegador")
    args = parser.parse_args()
    parsed = urlsplit(args.url)
    if parsed.scheme not in ("ws", "wss") or not parsed.hostname or not (parsed.path.startswith("/ws/live/") or parsed.path.startswith("/ws/participant/")):
        parser.error("URL WebSocket MiVote inválida")
    if parsed.scheme == "ws" and parsed.hostname not in ("127.0.0.1", "localhost"):
        parser.error("WS sem TLS só é permitido em loopback")
    cookie = getpass("Valor do cookie sessionid deste navegador (não será exibido): ")
    if not cookie or any(char in cookie for char in "\r\n; "):
        parser.error("Cookie inválido")
    port = parsed.port or (443 if parsed.scheme == "wss" else 80)
    host = parsed.hostname
    origin = f"{'https' if parsed.scheme == 'wss' else 'http'}://{host}"
    if parsed.port:
        origin += f":{port}"
    key = base64.b64encode(os.urandom(16)).decode()
    raw = socket.create_connection((host, port), timeout=8)
    with (ssl.create_default_context().wrap_socket(raw, server_hostname=host) if parsed.scheme == "wss" else raw) as connection:
        connection.settimeout(12)
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        request = (
            f"GET {path} HTTP/1.1\r\nHost: {host}{':' + str(port) if parsed.port else ''}\r\n"
            f"Origin: {origin}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nCookie: sessionid={cookie}\r\n\r\n"
        )
        connection.sendall(request.encode())
        head = b""
        while b"\r\n\r\n" not in head and len(head) < 16384:
            head += read_exact(connection, 1)
        lines = head.decode("latin1").split("\r\n")
        if " 101 " not in lines[0]:
            raise RuntimeError(f"Handshake recusado: {lines[0]}")
        headers = {name.lower(): value.strip() for name, value in (line.split(":", 1) for line in lines[1:] if ":" in line)}
        accept = headers.get("sec-websocket-accept", "")
        expected = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        if accept != expected:
            raise RuntimeError("Handshake sem confirmação WebSocket válida")
        first = receive_frame(connection)
        if first.get("type") != "snapshot":
            raise RuntimeError("Snapshot inicial ausente")
        send_text(connection, {"type": "heartbeat"})
        heartbeat = receive_frame(connection)
        if heartbeat.get("type") != "snapshot":
            raise RuntimeError("Heartbeat sem snapshot")
        print("Handshake, snapshot e heartbeat aprovados; revisão", heartbeat.get("revision"))
        if args.wait_event:
            event = receive_frame(connection)
            if "revision" not in event:
                raise RuntimeError("Evento sem revisão")
            print("Evento recebido:", event.get("type"), "revisão", event["revision"])


if __name__ == "__main__":
    main()
