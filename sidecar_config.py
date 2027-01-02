"""Page de configuration du sidecar (/robot/config).

Les réglages modifiés depuis la page sont enregistrés dans un fichier JSON du
volume /data (durable entre deux recréations du conteneur) et appliqués dans
os.environ, que config() relit à chaque requête : ils prennent effet tout de suite.
Le .env n'est pas modifié. Aucun secret n'est lisible ni modifiable ici.
"""

import base64
import hmac
import ipaddress
import json
import os
import re
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlparse

SETTINGS_FILE_ENV = "SIDECAR_SETTINGS_FILE"
DEFAULT_FILE = "/data/sidecar_settings.json"

# key, libellé, type, groupe, aide
FIELDS = [
    ("NANOBOT_HEAVY_WORDS", "Mots-clés qui envoient vers le preset lourd", "words", "nanobot",
     "Séparés par des virgules. Si la phrase contient l'un d'eux, le preset lourd est utilisé."),
    ("NANOBOT_HEAVY_CHARS", "Seuil de longueur vers le preset lourd (caractères)", "int", "nanobot",
     "Une phrase plus longue que ce seuil part vers le preset lourd."),
    ("NANOBOT_FAST", "Preset nanobot rapide", "name", "nanobot", "Nom du preset nanobot, ex. rapide."),
    ("NANOBOT_HEAVY", "Preset nanobot lourd", "name", "nanobot", "Nom du preset nanobot, ex. lourd."),
    ("NANOBOT_DELEGATE_ON_TAG", "Délégation rapide vers lourd", "bool", "nanobot",
     "Si le preset rapide répond [delegate] ou écrit un faux appel d'outil, reposer la question au preset lourd."),
    ("NANOBOT_URL", "Adresse de nanobot", "url", "nanobot", "Vide = chat envoyé directement à Lemonade."),
    ("NANOBOT_SESSION", "Session nanobot", "name", "nanobot",
     "Changer de session change l'historique utilisé. L'ancienne session n'est pas effacée."),
    ("NANOBOT_TIMEOUT", "Délai nanobot (secondes)", "float", "nanobot", ""),
    ("TTS_ENGINE", "Moteur de synthèse vocale", "choice", "voix",
     "auto = Pocket TTS (repli Kokoro), pocket = Pocket TTS, kokoro = forcer Kokoro."),
    ("TTS_FORMAT", "Format audio de la voix", "choice", "voix",
     "auto = format demandé par le client (PCM en flux ou MP3), pcm = forcer PCM, mp3 = forcer MP3."),
    ("POCKET_TTS_VOICE", "Voix Pocket TTS", "voice", "voix", "Voix par défaut de la synthèse Pocket TTS."),
    ("POCKET_TTS_URL", "Adresse Pocket TTS", "url", "voix", "Vide = Pocket TTS désactivé, Kokoro utilisé."),
    ("POCKET_TTS_TIMEOUT", "Délai Pocket TTS (secondes)", "float", "voix", ""),
    ("KOKORO_VOICE_FR", "Voix Kokoro française", "name", "voix", "Utilisée quand Pocket TTS ne répond pas."),
    ("KOKORO_VOICE_EN", "Voix Kokoro anglaise", "name", "voix", ""),
    ("KOKORO_MODEL", "Modèle Kokoro", "name", "voix", ""),
    ("COSYVOICE_HOST", "Adresse CosyVoice", "url", "voix", "Vide = CosyVoice désactivé."),
    ("COSYVOICE_MODEL", "Modèle CosyVoice", "name", "voix", ""),
    ("EMO_STT_MODEL", "Modèle de transcription (STT)", "name", "stt", ""),
    ("EMO_STT_FORCE_MODEL", "Imposer ce modèle STT", "bool", "stt",
     "Activé : le modèle ci-dessus est utilisé même si l'application envoie un autre modèle."),
    ("EMO_STT_TIMEOUT_S", "Délai STT principal (secondes)", "float", "stt", "Utilisé quand un STT de secours est configuré."),
    ("EMO_STT_FALLBACK_URL", "Adresse du STT de secours", "url", "stt", "Vide = aucun secours."),
    ("EMO_STT_FALLBACK_MODEL", "Modèle du STT de secours", "name", "stt", "Vide = même modèle que le principal."),
    ("EMO_STT_FALLBACK_TIMEOUT_S", "Délai du STT de secours (secondes)", "float", "stt", ""),
    ("EMO_STT_PROMPT", "Texte d'amorce Whisper", "text", "stt", "Noms propres à bien reconnaître. Vide = rien."),
    ("LEMONADE_HOST", "Adresse Lemonade", "url", "services", ""),
    ("EMO_CHAT_MODEL", "Modèle de chat de repli (Lemonade)", "name", "services", ""),
    ("VISION_MODEL", "Modèle de vision", "name", "services", ""),
    ("HERMES_URL", "Adresse Hermes", "url", "services", ""),
    ("SIDECAR_HEALTH_ENABLED", "Route de santé GET /health", "bool", "services",
     "Activé par défaut (expose cosyvoice_enabled). Désactiver seulement pour un ancien APK."),
]
FIELD_BY_KEY = {f[0]: f for f in FIELDS}
GROUPS = [
    ("nanobot", "Nanobot et délégation"),
    ("voix", "Voix et synthèse vocale"),
    ("stt", "Transcription (STT)"),
    ("services", "Autres services"),
]
TRUE = ("1", "true", "yes", "on")
CHOICES = {
    "TTS_ENGINE": [
        ("auto", "Automatique (Pocket TTS, repli Kokoro)"),
        ("pocket", "Pocket TTS (repli Kokoro)"),
        ("kokoro", "Kokoro uniquement"),
    ],
    "TTS_FORMAT": [
        ("auto", "Automatique (format demandé par le client)"),
        ("pcm", "PCM (flux)"),
        ("mp3", "MP3"),
    ],
}
NAME_RE = re.compile(r"^[\w .:/+@-]{0,200}$", re.UNICODE)

_lock = threading.RLock()
_base = {}
_loaded = False


def settings_path():
    return Path(os.environ.get(SETTINGS_FILE_ENV) or DEFAULT_FILE)


def _read_file():
    path = settings_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return {}
    values = raw.get("values", raw) if isinstance(raw, dict) else {}
    if not isinstance(values, dict):
        return {}
    return {k: str(v) for k, v in values.items() if k in FIELD_BY_KEY and isinstance(v, (str, int, float))}


def _write_file(values):
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".sidecar_settings.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "values": values}, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _snapshot_base():
    global _loaded
    if not _loaded:
        for key in FIELD_BY_KEY:
            _base[key] = os.environ.get(key)
        _loaded = True


def _apply(key, value):
    """value None = revenir à la valeur du .env / défaut."""
    if value is None:
        base = _base.get(key)
        if base is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = base
    else:
        os.environ[key] = value


def load_saved():
    """Au démarrage : mémorise les valeurs du .env puis applique les réglages enregistrés."""
    with _lock:
        _snapshot_base()
        saved = _read_file()
        for key, value in saved.items():
            _apply(key, value)
        return sorted(saved)


def validate(key, value):
    """Retourne (valeur normalisée, erreur)."""
    if key not in FIELD_BY_KEY:
        return None, f"paramètre non modifiable : {key}"
    kind = FIELD_BY_KEY[key][2]
    if isinstance(value, bool):
        value = "1" if value else "0"
    if not isinstance(value, (str, int, float)):
        return None, f"{key} : valeur invalide"
    value = str(value).strip()
    if any(ord(c) < 32 for c in value):
        return None, f"{key} : caractères de contrôle interdits"
    if len(value) > 2000:
        return None, f"{key} : valeur trop longue"
    if kind == "bool":
        low = value.lower()
        if low in TRUE:
            return "1", None
        if low in ("0", "false", "no", "off"):
            return "0", None
        return None, f"{key} : attendu activé ou désactivé"
    if kind == "int":
        if not value.isdigit() or not (1 <= int(value) <= 100000):
            return None, f"{key} : entier entre 1 et 100000 attendu"
        return str(int(value)), None
    if kind == "float":
        try:
            number = float(value.replace(",", "."))
        except ValueError:
            return None, f"{key} : nombre attendu"
        if not (0 < number <= 3600):
            return None, f"{key} : nombre entre 0 et 3600 attendu"
        return ("%g" % number), None
    if kind == "url":
        if not value:
            return "", None
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return None, f"{key} : adresse http:// ou https:// attendue"
        if parsed.username or parsed.password:
            return None, f"{key} : pas d'identifiant dans l'adresse"
        return value.rstrip("/"), None
    if kind == "choice":
        allowed = [c[0] for c in CHOICES.get(key, ())]
        low = value.lower()
        if low not in allowed:
            return None, f"{key} : valeur attendue parmi {', '.join(allowed)}"
        return low, None
    if kind in ("name", "voice"):
        if not NAME_RE.match(value):
            return None, f"{key} : caractères non autorisés"
        return value, None
    return value, None


def current(defaults):
    """État de chaque champ : valeur effective, valeur .env, origine."""
    with _lock:
        _snapshot_base()
        saved = _read_file()
        out = []
        for key, label, kind, group, help_text in FIELDS:
            base = _base.get(key)
            base_effective = base.strip() if base is not None and base.strip() else defaults.get(key, "")
            raw = os.environ.get(key)
            effective = raw.strip() if raw is not None and raw.strip() else defaults.get(key, "")
            if kind == "bool":
                if key in ("NANOBOT_DELEGATE_ON_TAG", "SIDECAR_HEALTH_ENABLED"):
                    effective = "0" if effective.lower() in ("0", "false", "no", "off") else "1"
                    base_effective = "0" if base_effective.lower() in ("0", "false", "no", "off") else "1"
                else:
                    effective = "1" if effective.lower() in TRUE else "0"
                    base_effective = "1" if base_effective.lower() in TRUE else "0"
            item = {
                "key": key, "label": label, "kind": kind, "group": group, "help": help_text,
                "value": effective, "env_value": base_effective,
                "overridden": key in saved, "restart": False,
            }
            if kind == "choice":
                item["choices"] = [{"value": v, "label": t} for v, t in CHOICES.get(key, ())]
            out.append(item)
        return out


def save(changes, resets, defaults):
    """Applique et enregistre. changes: {clé: valeur}, resets: [clés]. Retourne (ok, erreurs)."""
    errors = []
    normalized = {}
    if not isinstance(changes, dict):
        return False, ["format invalide"]
    resets = resets if isinstance(resets, list) else []
    for key, value in changes.items():
        norm, err = validate(key, value)
        if err:
            errors.append(err)
        else:
            normalized[key] = norm
    for key in resets:
        if key not in FIELD_BY_KEY:
            errors.append(f"paramètre non modifiable : {key}")
    if errors:
        return False, errors
    with _lock:
        _snapshot_base()
        saved = _read_file()
        for key in resets:
            saved.pop(key, None)
        for key, value in normalized.items():
            if key in resets:
                continue
            saved[key] = value
        try:
            _write_file(saved)
        except OSError as exc:
            return False, [f"enregistrement impossible : {type(exc).__name__}"]
        for key in resets:
            _apply(key, None)
        for key, value in normalized.items():
            if key not in resets:
                _apply(key, value)
    return True, []


def _client_is_local(addr):
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private


def write_check(headers, client_addr):
    """(code, erreur) ou (200, None) si l'écriture est permise."""
    if not _client_is_local(client_addr):
        return 403, "écriture refusée hors du réseau local"
    host = (headers.get("Host") or "").strip().lower()
    origin = headers.get("Origin") or headers.get("Referer") or ""
    if not origin or urlparse(origin).netloc.lower() != host:
        return 403, "origine refusée"
    key = os.environ.get("SIDECAR_ADMIN_KEY", "").strip()
    if key:
        auth = headers.get("Authorization") or ""
        given = ""
        if auth.startswith("Basic "):
            try:
                decoded = base64.b64decode(auth[6:].strip()).decode("utf-8", "replace")
                given = decoded.split(":", 1)[1] if ":" in decoded else decoded
            except Exception:
                given = ""
        elif auth.startswith("Bearer "):
            given = auth[7:].strip()
        given = given or (headers.get("X-Admin-Key") or "").strip()
        if not hmac.compare_digest(given.encode(), key.encode()):
            return 401, "clé d'administration requise"
    return 200, None


def admin_key_set():
    return bool(os.environ.get("SIDECAR_ADMIN_KEY", "").strip())


def page():
    return Path(__file__).with_name("robot_config.html").read_bytes()
