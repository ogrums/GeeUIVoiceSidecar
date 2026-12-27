"""Bidirectional command channel for the robot. Stdlib WebSocket (RFC 6455).

The phone/robot opens ``GET /robot`` with ``Upgrade: websocket`` on the same
port as the sidecar. Each frame is one JSON object.

Server → robot: ``command``, ``speak``.
Robot → server: ``ack``, ``status``, ``event``.

``ROBOT_WS_TOKEN`` (optional) must match the ``X-Robot-Token`` header or the
``token`` query parameter. Empty means the LAN is trusted, same as the rest
of the sidecar.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import struct
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import face_lipsync
import face_tags

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
PATH = "/robot"
SIM_PATH = "/robot/sim"
FACE_JS = "/robot/face.js"
BODY_JS = "/robot/body.js"
COMMAND_PATH = "/robot/command"
SPEAK_PATH = "/robot/speak"
FACE_PLAN_PATH = "/robot/face_plan"
MAX_PAYLOAD = 65536

ACTIONS = {"expression", "motor", "light", "antenna", "display", "photo", "volume"}
MOTORS = {"forward", "back", "stop", "home"}
CONFIRM_MOTORS = {"forward", "back", "home"}
COLORS = {"red", "green", "blue", "orange", "white", "yellow", "purple", "cyan", "black"}
EMOTIONS = {"neutral", "happy", "sad", "angry", "fear", "surprise", "disgust"}
VOLUME = {"up", "down"}
EVENTS = {"cliff", "obstacle", "touch"}
FACE = re.compile(r"^h\d{4}$")
TAG = re.compile(r"\[(move|volume|light|photo|home)(?::([a-zA-Z]+))?\]")

# Same motion numbers as GeeUIVoice ActionTags / SkillRouter.
MOTOR_NUMBERS = {"forward": 98, "back": 64, "stop": 0}


class ProtocolError(ValueError):
    """A frame or a field the other side must not trust."""


def token_required():
    return os.environ.get("ROBOT_WS_TOKEN", "").strip()


def accept_key(key):
    """RFC 6455 handshake accept value for a Sec-WebSocket-Key."""
    digest = hashlib.sha1((key.strip() + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def _as_int(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ProtocolError(f"{name} invalide")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ProtocolError(f"{name} invalide") from None
    return number


def build_command(command_id, action, fields=None):
    """A server→robot command, or ProtocolError if a field is not allowed."""
    fields = fields or {}
    action = (action or "").strip().lower()
    if action not in ACTIONS:
        raise ProtocolError(f"action inconnue: {action}")
    message = {"type": "command", "id": command_id, "action": action}
    if action == "expression":
        raw_code = fields.get("code")
        raw_params = fields.get("params")
        if raw_code is not None and str(raw_code).strip():
            code = str(raw_code).strip().lower()
            if not FACE.match(code):
                raise ProtocolError("code visage attendu (h0006)")
            message["code"] = code
        if raw_params is not None:
            try:
                message["params"] = face_tags.validate_face_params(raw_params)
            except ValueError as exc:
                raise ProtocolError(str(exc)) from None
        if "code" not in message and "params" not in message:
            raise ProtocolError("code visage attendu (h0006)")
        if fields.get("hold_ms") is not None:
            hold = _as_int(fields["hold_ms"], "hold_ms")
            if not 0 <= hold <= 10_000:
                raise ProtocolError("hold_ms hors limites")
            message["hold_ms"] = hold
    elif action == "motor":
        cmd = str(fields.get("cmd") or "").strip().lower()
        if cmd not in MOTORS:
            raise ProtocolError("cmd moteur inconnu")
        message["cmd"] = cmd
        if fields.get("duration_ms") is not None:
            duration = _as_int(fields["duration_ms"], "duration_ms")
            if not 0 <= duration <= 10_000:
                raise ProtocolError("duration_ms hors limites")
            message["duration_ms"] = duration
        if cmd in CONFIRM_MOTORS:
            message["needs_confirm"] = True
    elif action == "light":
        if fields.get("on") is False or str(fields.get("color") or "").lower() == "off":
            message["on"] = False
        else:
            color = str(fields.get("color") or "").strip().lower()
            if color not in COLORS:
                raise ProtocolError("couleur inconnue")
            message["on"] = True
            message["color"] = color
    elif action == "antenna":
        angle = _as_int(fields.get("angle"), "angle")
        if not 0 <= angle <= 180:
            raise ProtocolError("angle hors limites")
        message["angle"] = angle
    elif action == "display":
        text = str(fields.get("text") or "").strip()
        if not text or len(text) > 120:
            raise ProtocolError("texte d'écran invalide")
        message["text"] = text
    elif action == "volume":
        cmd = str(fields.get("cmd") or "").strip().lower()
        if cmd not in VOLUME:
            raise ProtocolError("volume inconnu")
        message["cmd"] = cmd
    return message


def build_speak(text, emotion="neutral"):
    """A line the robot should say without going through the chat model."""
    spoken = (text or "").strip()
    if not spoken or len(spoken) > 400:
        raise ProtocolError("texte à dire invalide")
    tone = (emotion or "neutral").strip().lower()
    if tone == "disgusted":
        tone = "disgust"
    if tone not in EMOTIONS:
        raise ProtocolError("émotion inconnue")
    return {"type": "speak", "text": spoken, "emotion": tone}


def parse_client(message):
    """Check one robot→server object. Returns a small trusted copy."""
    if not isinstance(message, dict):
        raise ProtocolError("objet JSON attendu")
    kind = message.get("type")
    if kind == "ack":
        command_id = message.get("id")
        if not isinstance(command_id, str) or not command_id or len(command_id) > 40:
            raise ProtocolError("ack sans id")
        if not isinstance(message.get("ok"), bool):
            raise ProtocolError("ack sans ok")
        out = {"type": "ack", "id": command_id, "ok": message["ok"]}
        if message.get("error"):
            out["error"] = str(message["error"])[:200]
        return out
    if kind == "status":
        out = {"type": "status"}
        if "battery" in message:
            battery = _as_int(message["battery"], "battery")
            if not 0 <= battery <= 100:
                raise ProtocolError("battery hors limites")
            out["battery"] = battery
        if "charging" in message:
            if not isinstance(message["charging"], bool):
                raise ProtocolError("charging invalide")
            out["charging"] = message["charging"]
        if message.get("face"):
            face = str(message["face"]).strip().lower()
            if not FACE.match(face):
                raise ProtocolError("face invalide")
            out["face"] = face
        if "motor_ready" in message:
            if not isinstance(message["motor_ready"], bool):
                raise ProtocolError("motor_ready invalide")
            out["motor_ready"] = message["motor_ready"]
        return out
    if kind == "event":
        name = str(message.get("name") or "")
        if name not in EVENTS:
            raise ProtocolError("event inconnu")
        if not isinstance(message.get("value"), bool):
            raise ProtocolError("event value invalide")
        return {"type": "event", "name": name, "value": message["value"]}
    raise ProtocolError("type inconnu")


def tags_to_commands(text, auto_markup=False):
    """Turn GeeUIVoice action and inline face tags into (action, fields) pairs.

    Unknown or invalid tags are skipped. When auto_markup is True, local rules
    also add default face tags before extracting expression commands.
    """
    found = []
    for match in TAG.finditer(text or ""):
        kind = match.group(1)
        arg = (match.group(2) or "").lower() or None
        if kind == "move" and arg in {"forward", "back"}:
            found.append(("motor", {"cmd": arg}))
        elif kind == "home" and arg is None:
            found.append(("motor", {"cmd": "home"}))
        elif kind == "light" and arg == "off":
            found.append(("light", {"on": False}))
        elif kind == "light" and arg in COLORS:
            found.append(("light", {"color": arg, "on": True}))
        elif kind == "photo" and arg is None:
            found.append(("photo", {}))
        elif kind == "volume" and arg in VOLUME:
            found.append(("volume", {"cmd": arg}))
    parsed = face_tags.parse_face_tags(text or "", auto_markup=auto_markup)
    for cue in parsed["cues"]:
        fields = {}
        if "code" in cue:
            fields["code"] = cue["code"]
        if "params" in cue:
            fields["params"] = cue["params"]
        if "hold_ms" in cue:
            fields["hold_ms"] = cue["hold_ms"]
        if fields:
            found.append(("expression", fields))
    return found


def encode_frame(payload, opcode=0x1):
    """One server frame. Server frames are never masked."""
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    length = len(payload)
    if length > MAX_PAYLOAD:
        raise ProtocolError("frame trop grande")
    header = bytearray([0x80 | (opcode & 0x0F)])
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header += struct.pack("!H", length)
    else:
        header.append(127)
        header += struct.pack("!Q", length)
    return bytes(header) + payload


def encode_client_frame(payload, opcode=0x1):
    """A masked client frame, used by tests and by a stdlib robot."""
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    mask = os.urandom(4)
    masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    length = len(payload)
    header = bytearray([0x80 | (opcode & 0x0F), 0x80])
    if length < 126:
        header[1] |= length
    elif length < 65536:
        header[1] |= 126
        header += struct.pack("!H", length)
    else:
        header[1] |= 127
        header += struct.pack("!Q", length)
    return bytes(header) + mask + masked


def _read_exact(stream, count):
    buf = bytearray()
    while len(buf) < count:
        chunk = stream.read(count - len(buf))
        if not chunk:
            raise ConnectionError("socket fermée")
        buf += chunk
    return bytes(buf)


def read_frame(stream):
    """Read one frame from a buffered reader. Client frames must be masked."""
    first, second = _read_exact(stream, 2)
    opcode = first & 0x0F
    masked = (second & 0x80) != 0
    length = second & 0x7F
    if length == 126:
        length = struct.unpack("!H", _read_exact(stream, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", _read_exact(stream, 8))[0]
    if length > MAX_PAYLOAD:
        raise ProtocolError("frame trop grande")
    mask = _read_exact(stream, 4) if masked else b""
    data = _read_exact(stream, length) if length else b""
    if masked:
        data = bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))
    elif opcode in (0x1, 0x2) and length:
        # A client text/binary frame without a mask is illegal (RFC 6455).
        raise ProtocolError("frame client non masquée")
    return opcode, data


class Hub:
    """Connected robots and the last status they reported."""

    def __init__(self):
        self.lock = threading.Lock()
        self.clients = {}
        self.status = None
        self.events = []
        self.acks = {}
        self._seq = 0

    def next_id(self):
        with self.lock:
            self._seq += 1
            return f"c{self._seq}"

    def add(self, client_id, send):
        with self.lock:
            self.clients[client_id] = send

    def remove(self, client_id):
        with self.lock:
            self.clients.pop(client_id, None)

    def connected(self):
        with self.lock:
            return len(self.clients)

    def broadcast(self, message):
        raw = json.dumps(message, ensure_ascii=False)
        with self.lock:
            sends = list(self.clients.items())
        dead = []
        for client_id, send in sends:
            try:
                send(raw)
            except (ConnectionError, OSError, BrokenPipeError):
                dead.append(client_id)
        for client_id in dead:
            self.remove(client_id)
        return len(sends) - len(dead)

    def send_command(self, action, **fields):
        message = build_command(self.next_id(), action, fields)
        self.broadcast(message)
        return message

    def send_speak(self, text, emotion="neutral"):
        message = build_speak(text, emotion)
        self.broadcast(message)
        return message

    def relay_tags(self, text, auto_markup=False):
        """Push one command per recognized action or face tag. Returns the commands sent."""
        sent = []
        for action, fields in tags_to_commands(text, auto_markup=auto_markup):
            sent.append(self.send_command(action, **fields))
        return sent

    def record(self, message):
        with self.lock:
            if message["type"] == "ack":
                self.acks[message["id"]] = message
            elif message["type"] == "status":
                self.status = message
            elif message["type"] == "event":
                self.events.append(message)
                self.events = self.events[-32:]


hub = Hub()


def reset_hub():
    """Replace the process-wide hub. Tests use this; the server does not."""
    global hub
    hub = Hub()
    return hub


def public_config():
    return {
        "robot_ws": True,
        "robot_clients": hub.connected(),
        "robot_token_required": bool(token_required()),
        "face_lipsync": face_lipsync.lipsync_enabled_by_default(),
    }


def _authorized(handler):
    expected = token_required()
    if not expected:
        return True
    given = (handler.headers.get("X-Robot-Token") or "").strip()
    if not given:
        query = parse_qs(urlparse(handler.path).query)
        given = (query.get("token") or [""])[0].strip()
    return hmac.compare_digest(given, expected)


def _reject(handler, code, payload):
    body = json.dumps(payload).encode("utf-8")
    reason = "Unauthorized" if code == 401 else "Bad Request"
    if code == 426:
        reason = "Upgrade Required"
    raw = (
        f"HTTP/1.1 {code} {reason}\r\n"
        "Content-Type: application/json; charset=utf-8\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Access-Control-Allow-Origin: *\r\n"
        "Connection: close\r\n"
        "\r\n"
    ).encode("ascii") + body
    handler.wfile.write(raw)
    handler.wfile.flush()


def maybe_http(handler, method, body=b""):
    """Simulator page and command injection. True if this request is finished."""
    path = handler.path.split("?", 1)[0]
    if method == "OPTIONS" and path in (SIM_PATH, FACE_JS, BODY_JS, COMMAND_PATH, SPEAK_PATH, FACE_PLAN_PATH):
        _cors(handler, 204, b"")
        return True
    if method == "GET" and path == SIM_PATH:
        _cors(handler, 200, _sim_page(), "text/html; charset=utf-8")
        return True
    if method == "GET" and path in (FACE_JS, BODY_JS):
        filename = "robot_face.js" if path == FACE_JS else "robot_body.js"
        _cors(handler, 200, _static(filename), "text/javascript; charset=utf-8")
        return True
    if method == "POST" and path in (COMMAND_PATH, SPEAK_PATH, FACE_PLAN_PATH):
        if not _authorized(handler):
            _reject(handler, 401, {"error": "jeton robot invalide"})
            return True
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            _reject(handler, 400, {"error": "json invalide"})
            return True
        if not isinstance(data, dict):
            _reject(handler, 400, {"error": "objet JSON attendu"})
            return True
        try:
            if path == FACE_PLAN_PATH:
                plan = face_lipsync.build_face_plan(
                    data.get("text") or "",
                    duration_ms=data.get("duration_ms"),
                    envelope=data.get("envelope"),
                    window_ms=int(data.get("window_ms") or 40),
                    lang=str(data.get("lang") or "fr-fr"),
                    auto_markup=bool(data.get("auto_markup", True)),
                    lipsync=data.get("lipsync"),
                )
                _cors(handler, 200, json.dumps(plan, ensure_ascii=False).encode("utf-8"))
                return True
            if path == SPEAK_PATH:
                message = build_speak(data.get("text"), data.get("emotion") or "neutral")
            else:
                fields = {
                    key: data[key]
                    for key in ("code", "params", "hold_ms", "cmd", "color", "on", "angle", "text", "duration_ms")
                    if key in data
                }
                message = build_command(hub.next_id(), data.get("action"), fields)
        except ProtocolError as exc:
            _reject(handler, 400, {"error": str(exc)})
            return True
        delivered = hub.broadcast(message)
        _cors(handler, 200, json.dumps({**message, "delivered": delivered}, ensure_ascii=False).encode("utf-8"))
        return True
    return False


def _sim_page():
    return _static("robot_sim.html")


def _static(name):
    return Path(__file__).with_name(name).read_bytes()


def _cors(handler, code, payload, content_type="application/json; charset=utf-8"):
    reason = "No Content" if code == 204 else "OK"
    raw = (
        f"HTTP/1.1 {code} {reason}\r\n"
        f"Content-Type: {content_type}\r\n"
        f"Content-Length: {len(payload)}\r\n"
        "Access-Control-Allow-Origin: *\r\n"
        "Access-Control-Allow-Headers: Content-Type, X-Robot-Token\r\n"
        "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
        "Connection: close\r\n"
        "\r\n"
    ).encode("ascii") + payload
    handler.wfile.write(raw)
    handler.wfile.flush()


def maybe_upgrade(handler, log=print):
    """Take over a GET that wants the robot socket. True if this request is finished."""
    path = handler.path.split("?", 1)[0]
    if path != PATH:
        return False
    upgrade = (handler.headers.get("Upgrade") or "").lower()
    if "websocket" not in upgrade:
        _reject(handler, 426, {"error": "websocket required", "connected": hub.connected()})
        return True
    if not _authorized(handler):
        _reject(handler, 401, {"error": "jeton robot invalide"})
        return True
    key = (handler.headers.get("Sec-WebSocket-Key") or "").strip()
    if not key:
        _reject(handler, 400, {"error": "Sec-WebSocket-Key manquant"})
        return True
    accept = accept_key(key)
    _serve(handler, log, accept)
    return True


def _serve(handler, log, accept):
    client_id = f"{handler.client_address[0]}:{handler.client_address[1]}"
    write_lock = threading.Lock()

    def send_text(text):
        frame = encode_frame(text if isinstance(text, str) else json.dumps(text))
        with write_lock:
            handler.wfile.write(frame)
            handler.wfile.flush()

    hub.add(client_id, send_text)
    try:
        handshake = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n"
            "\r\n"
        ).encode("ascii")
        with write_lock:
            handler.wfile.write(handshake)
            handler.wfile.flush()
        log(f"robot ws open {client_id}")
        while True:
            opcode, data = read_frame(handler.rfile)
            if opcode == 0x8:
                with write_lock:
                    handler.wfile.write(encode_frame(data[:125], opcode=0x8))
                    handler.wfile.flush()
                break
            if opcode == 0x9:
                with write_lock:
                    handler.wfile.write(encode_frame(data[:125], opcode=0xA))
                    handler.wfile.flush()
                continue
            if opcode == 0xA or opcode == 0x0:
                continue
            if opcode != 0x1:
                break
            try:
                parsed = parse_client(json.loads(data.decode("utf-8")))
            except (ProtocolError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                send_text(json.dumps({"type": "error", "error": str(exc)[:200]}, ensure_ascii=False))
                continue
            hub.record(parsed)
    except (ConnectionError, OSError, BrokenPipeError, ProtocolError):
        pass
    finally:
        hub.remove(client_id)
        log(f"robot ws close {client_id}")
