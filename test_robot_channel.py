"""Cahier de test exécutable du canal WebSocket /robot.

Couvre le protocole (champs, refus), le framing RFC 6455, et un aller-retour
réel sur un socket (handshake, commande, ack, status, ping, deux clients).
"""

import json
import os
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import robot_channel as rc


def _read_http_head(sock):
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
    head, _, rest = data.partition(b"\r\n\r\n")
    return head.decode("iso-8859-1"), rest


def _get(port, path):
    sock = socket.create_connection(("127.0.0.1", port), timeout=3)
    sock.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n".encode())
    head, rest = _read_http_head(sock)
    while True:
        chunk = sock.recv(65536)
        if not chunk:
            break
        rest += chunk
    sock.close()
    return head, rest


def _open_client(port, token=None, path="/robot"):
    sock = socket.create_connection(("127.0.0.1", port), timeout=3)
    key = "dGhlIHNhbXBsZSBub25jZQ=="
    lines = [
        f"GET {path} HTTP/1.1",
        "Host: 127.0.0.1",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {key}",
        "Sec-WebSocket-Version: 13",
    ]
    if token:
        lines.append(f"X-Robot-Token: {token}")
    sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
    head, rest = _read_http_head(sock)
    return sock, head, rest


class ProtocolTest(unittest.TestCase):
    def test_rfc_accept_key(self):
        self.assertEqual("s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", rc.accept_key("dGhlIHNhbXBsZSBub25jZQ=="))

    def test_expression_and_motor_confirm(self):
        face = rc.build_command("c1", "expression", {"code": "H0006"})
        self.assertEqual({"type": "command", "id": "c1", "action": "expression", "code": "h0006"}, face)
        walk = rc.build_command("c2", "motor", {"cmd": "forward", "duration_ms": 800})
        self.assertTrue(walk["needs_confirm"])
        self.assertEqual(800, walk["duration_ms"])
        stop = rc.build_command("c3", "motor", {"cmd": "stop"})
        self.assertNotIn("needs_confirm", stop)

    def test_rejects_unknown_and_out_of_range(self):
        with self.assertRaises(rc.ProtocolError):
            rc.build_command("c", "reboot", {})
        with self.assertRaises(rc.ProtocolError):
            rc.build_command("c", "expression", {"code": "not-a-face"})
        with self.assertRaises(rc.ProtocolError):
            rc.build_command("c", "motor", {"cmd": "forward", "duration_ms": 99999})
        with self.assertRaises(rc.ProtocolError):
            rc.build_command("c", "light", {"color": "pink"})
        with self.assertRaises(rc.ProtocolError):
            rc.build_command("c", "antenna", {"angle": 200})
        with self.assertRaises(rc.ProtocolError):
            rc.build_speak("   ")
        with self.assertRaises(rc.ProtocolError):
            rc.build_speak("salut", "furious")

    def test_client_messages(self):
        ack = rc.parse_client({"type": "ack", "id": "c1", "ok": False, "error": "en charge"})
        self.assertFalse(ack["ok"])
        status = rc.parse_client({"type": "status", "battery": "87", "charging": False, "face": "h0059"})
        self.assertEqual(87, status["battery"])
        event = rc.parse_client({"type": "event", "name": "cliff", "value": True})
        self.assertEqual("cliff", event["name"])
        with self.assertRaises(rc.ProtocolError):
            rc.parse_client({"type": "status", "battery": 140})
        with self.assertRaises(rc.ProtocolError):
            rc.parse_client({"type": "command", "action": "motor"})
        with self.assertRaises(rc.ProtocolError):
            rc.parse_client(["nope"])

    def test_action_tags_become_commands(self):
        text = "D'accord. [happy] [move:forward] [light:purple] [photo]"
        self.assertEqual(
            [("motor", {"cmd": "forward"}), ("light", {"color": "purple", "on": True}), ("photo", {})],
            rc.tags_to_commands(text),
        )
        self.assertEqual([], rc.tags_to_commands("[move:sideways] [reboot]"))

    def test_frames_roundtrip_and_mask(self):
        encoded = rc.encode_client_frame('{"type":"status","battery":1,"charging":false}')
        opcode, payload = rc.read_frame(_Reader(encoded))
        self.assertEqual(0x1, opcode)
        self.assertIn(b"battery", payload)
        server = rc.encode_frame("bonjour")
        self.assertEqual(0, server[1] & 0x80)
        with self.assertRaises(rc.ProtocolError):
            rc.read_frame(_Reader(server))


class _Reader:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def read(self, count):
        chunk = self.data[self.offset:self.offset + count]
        self.offset += len(chunk)
        return chunk


class LiveSocketTest(unittest.TestCase):
    def setUp(self):
        rc.reset_hub()
        os.environ.pop("ROBOT_WS_TOKEN", None)
        self.server = _serve()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        os.environ.pop("ROBOT_WS_TOKEN", None)

    def test_command_ack_status_and_ping(self):
        sock, head, rest = _open_client(self.port)
        self.assertIn("101", head.split("\r\n", 1)[0])
        self.assertIn("s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", head)
        self.addCleanup(sock.close)
        sent = rc.hub.send_command("expression", code="h0006")
        raw = _read_one_text(sock, rest)
        message = json.loads(raw)
        self.assertEqual(sent["id"], message["id"])
        self.assertEqual("h0006", message["code"])
        self.assertEqual(0, _last_frame_masked)
        sock.sendall(rc.encode_client_frame(json.dumps({
            "type": "ack", "id": message["id"], "ok": True,
        })))
        sock.sendall(rc.encode_client_frame(json.dumps({
            "type": "status", "battery": 87, "charging": False, "face": "h0059", "motor_ready": True,
        })))
        sock.sendall(rc.encode_client_frame(b"hi", opcode=0x9))
        pong = _read_one(sock)
        self.assertEqual(0xA, pong[0])
        self.assertEqual(b"hi", pong[1])
        for _ in range(20):
            if rc.hub.status and rc.hub.acks.get(message["id"]):
                break
            threading.Event().wait(0.05)
        self.assertTrue(rc.hub.acks[message["id"]]["ok"])
        self.assertEqual(87, rc.hub.status["battery"])
        self.assertEqual(1, rc.hub.connected())

    def test_two_clients_both_receive(self):
        first, _, rest_a = _open_client(self.port)
        second, _, rest_b = _open_client(self.port)
        self.addCleanup(first.close)
        self.addCleanup(second.close)
        for _ in range(20):
            if rc.hub.connected() == 2:
                break
            threading.Event().wait(0.05)
        rc.hub.send_speak("Je réfléchis…", "neutral")
        heard_a = json.loads(_read_one_text(first, rest_a))
        heard_b = json.loads(_read_one_text(second, rest_b))
        self.assertEqual("Je réfléchis…", heard_a["text"])
        self.assertEqual(heard_a, heard_b)

    def test_bad_json_returns_error_and_does_not_drop(self):
        sock, _, rest = _open_client(self.port)
        self.addCleanup(sock.close)
        sock.sendall(rc.encode_client_frame("{"))
        error = json.loads(_read_one_text(sock, rest))
        self.assertEqual("error", error["type"])
        sock.sendall(rc.encode_client_frame(json.dumps({"type": "event", "name": "touch", "value": True})))
        for _ in range(20):
            if rc.hub.events:
                break
            threading.Event().wait(0.05)
        self.assertEqual("touch", rc.hub.events[-1]["name"])

    def test_token_required(self):
        os.environ["ROBOT_WS_TOKEN"] = "secret"
        denied, head, _ = _open_client(self.port)
        denied.close()
        self.assertIn("401", head.split("\r\n", 1)[0])
        allowed, head, _ = _open_client(self.port, token="secret")
        allowed.close()
        self.assertIn("101", head.split("\r\n", 1)[0])

    def test_plain_get_asks_for_upgrade(self):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        sock.sendall(b"GET /robot HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        head, _ = _read_http_head(sock)
        sock.close()
        self.assertIn("426", head.split("\r\n", 1)[0])

    def test_relay_tags_reaches_the_robot(self):
        sock, _, rest = _open_client(self.port)
        self.addCleanup(sock.close)
        sent = rc.hub.relay_tags("[happy] j'avance [move:forward]")
        self.assertEqual("forward", sent[0]["cmd"])
        self.assertTrue(sent[0]["needs_confirm"])
        message = json.loads(_read_one_text(sock, rest))
        self.assertEqual("motor", message["action"])

    def test_simulator_page_and_injected_command(self):
        page = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        page.sendall(b"GET /robot/sim HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        head, rest = _read_http_head(page)
        while True:
            chunk = page.recv(4096)
            if not chunk:
                break
            rest += chunk
        page.close()
        self.assertIn("200", head.split("\r\n", 1)[0])
        page_text = rest.decode("utf-8")
        self.assertIn("RUX simulé", page_text)
        self.assertIn("/robot/face.js", page_text)
        self.assertIn("/robot/body.js", page_text)
        self.assertIn("RuxFace", page_text)
        self.assertIn("/v1/chat/completions", page_text)
        self.assertIn("/v1/audio/transcriptions", page_text)

        sock, _, pending = _open_client(self.port)
        self.addCleanup(sock.close)
        body = json.dumps({"action": "expression", "code": "h0006"}).encode()
        push = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        push.sendall(
            b"POST /robot/command HTTP/1.1\r\nHost: 127.0.0.1\r\n"
            + f"Content-Length: {len(body)}\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n".encode()
            + body
        )
        posted, _ = _read_http_head(push)
        push.close()
        self.assertIn("200", posted.split("\r\n", 1)[0])
        message = json.loads(_read_one_text(sock, pending))
        self.assertEqual("expression", message["action"])
        self.assertEqual("h0006", message["code"])

        bad = json.dumps({"action": "reboot"}).encode()
        push = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        push.sendall(
            b"POST /robot/command HTTP/1.1\r\nHost: 127.0.0.1\r\n"
            + f"Content-Length: {len(bad)}\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n".encode()
            + bad
        )
        posted, _ = _read_http_head(push)
        push.close()
        self.assertIn("400", posted.split("\r\n", 1)[0])

    def test_face_and_body_scripts(self):
        face = _get(self.port, "/robot/face.js")
        self.assertIn("200", face[0].split("\r\n", 1)[0])
        face_body = face[1]
        self.assertIn(b"gl_FragColor", face_body)
        self.assertIn(b"RuxFace", face_body)
        self.assertIn(b"h0006", face_body)
        body = _get(self.port, "/robot/body.js")
        self.assertIn("200", body[0].split("\r\n", 1)[0])
        self.assertIn(b"RuxBody", body[1])
        self.assertIn("oreilles".encode(), body[1])


_last_frame_masked = 0


def _read_one(sock, pending=b""):
    global _last_frame_masked
    buf = bytearray(pending)

    def take(count):
        while len(buf) < count:
            chunk = sock.recv(4096)
            if not chunk:
                raise ConnectionError("closed")
            buf.extend(chunk)
        out = bytes(buf[:count])
        del buf[:count]
        return out

    first, second = take(2)
    _last_frame_masked = second & 0x80
    length = second & 0x7F
    if length == 126:
        length = int.from_bytes(take(2), "big")
    elif length == 127:
        length = int.from_bytes(take(8), "big")
    data = take(length)
    return first & 0x0F, data


def _read_one_text(sock, pending=b""):
    opcode, data = _read_one(sock, pending)
    if opcode != 0x1:
        raise AssertionError(f"expected text frame, got opcode {opcode}")
    return data.decode()


def _serve():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if rc.maybe_http(self, "GET"):
                return
            if not rc.maybe_upgrade(self, log=lambda *_: None):
                self.send_error(404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length)
            if not rc.maybe_http(self, "POST", body):
                self.send_error(404)

        def log_message(self, fmt, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    unittest.main()
