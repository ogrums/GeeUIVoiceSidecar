"""Moteur d'humeur et de personnalité persistant pour RUX (100 % local sur nimbus).

Trois axes bornés (energy, valence, curiosity) qui évoluent sur plusieurs heures selon
le rythme jour/nuit (Europe/Paris) et les interactions, plus un profil relationnel léger
par personne reconnue. Persistance atomique en JSON local (hors git).
"""

from datetime import datetime
import json
import math
import os
import tempfile
import threading
import time
from zoneinfo import ZoneInfo

PARIS_TZ = ZoneInfo("Europe/Paris")

# Bornes douces : RUX ne devient jamais grognon, dépressif ni collant.
BOUNDS = {
    "energy": (0.25, 0.95),
    "valence": (0.30, 0.90),
    "curiosity": (0.20, 0.85),
}

# Constantes de temps de retour à l'équilibre (secondes).
TAU_SEC = {
    "energy": 3.0 * 3600.0,
    "valence": 4.0 * 3600.0,
    "curiosity": 3.0 * 3600.0,
}

# Profils de tempérament de base (équilibre de journée).
TEMPERAMENTS = {
    "curieux_pose": {"energy": 0.68, "valence": 0.66, "curiosity": 0.58},
    "calme": {"energy": 0.56, "valence": 0.64, "curiosity": 0.44},
    "enjoue": {"energy": 0.78, "valence": 0.76, "curiosity": 0.68},
}

DEFAULT_TEMPERAMENT = "curieux_pose"

# Effet modéré d'un ton vocal entendu sur la valence de fond.
TONE_VALENCE_DELTA = {
    "happy": 0.06,
    "surprised": 0.03,
    "neutral": 0.01,
    "sad": -0.04,
    "fearful": -0.03,
    "angry": -0.05,
    "disgusted": -0.04,
}


def _clamp(axis, value):
    lo, hi = BOUNDS[axis]
    return max(lo, min(hi, float(value)))


def _truthy(raw, default=False):
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on", "oui"}


def circadian_targets(now_ts, temperament=DEFAULT_TEMPERAMENT):
    """Points d'équilibre des 3 axes selon l'heure locale Europe/Paris."""
    base = TEMPERAMENTS.get(temperament, TEMPERAMENTS[DEFAULT_TEMPERAMENT])
    dt = datetime.fromtimestamp(now_ts, tz=PARIS_TZ)
    hour = dt.hour + dt.minute / 60.0
    e, v, c = base["energy"], base["valence"], base["curiosity"]
    if 7.0 <= hour < 11.0:
        # Matin : éveil progressif, curiosité fraîche
        return (_clamp("energy", e + 0.04), _clamp("valence", v + 0.02), _clamp("curiosity", c + 0.05))
    if 11.0 <= hour < 20.0:
        # Journée : équilibre nominal
        return (_clamp("energy", e), _clamp("valence", v), _clamp("curiosity", c))
    if 20.0 <= hour < 23.0:
        # Soirée : plus calme et posé
        return (_clamp("energy", e - 0.22), _clamp("valence", v), _clamp("curiosity", c - 0.14))
    # Nuit (23h-7h) : mode assoupi
    return (_clamp("energy", 0.28), _clamp("valence", max(0.50, v - 0.06)), _clamp("curiosity", 0.25))


class MoodEngine:
    """Moteur d'humeur lent et persistant, thread-safe."""

    def __init__(
        self,
        state_path=None,
        temperament=None,
        enabled=None,
        prompt_inject=None,
        now_fn=None,
    ):
        self._lock = threading.RLock()
        self._now = now_fn or time.time
        self.state_path = state_path or os.environ.get("MOOD_STATE_PATH", "/data/mood_state.json")
        self.temperament = (
            temperament
            or os.environ.get("MOOD_TEMPERAMENT", DEFAULT_TEMPERAMENT).strip().lower()
            or DEFAULT_TEMPERAMENT
        )
        if self.temperament not in TEMPERAMENTS:
            self.temperament = DEFAULT_TEMPERAMENT
        self.enabled = _truthy(os.environ.get("MOOD_ENGINE_ENABLED"), True) if enabled is None else bool(enabled)
        self.prompt_inject = (
            _truthy(os.environ.get("MOOD_PROMPT_INJECT"), False)
            if prompt_inject is None
            else bool(prompt_inject)
        )
        now = self._now()
        te, tv, tc = circadian_targets(now, self.temperament)
        self._energy = te
        self._valence = tv
        self._curiosity = tc
        self._updated_at = now
        self._last_interaction_at = 0.0
        self._people = {}
        self._load()

    def _load(self):
        if not self.state_path or not os.path.exists(self.state_path):
            return
        try:
            with open(self.state_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if not isinstance(raw, dict):
                return
            self._energy = _clamp("energy", raw.get("energy", self._energy))
            self._valence = _clamp("valence", raw.get("valence", self._valence))
            self._curiosity = _clamp("curiosity", raw.get("curiosity", self._curiosity))
            self._updated_at = float(raw.get("updated_at", self._updated_at))
            self._last_interaction_at = float(raw.get("last_interaction_at", 0.0))
            people = raw.get("people")
            if isinstance(people, dict):
                self._people = people
        except Exception:
            # Fichier corrompu ou illisible : on repart proprement sur l'équilibre.
            pass

    def _save(self):
        if not self.state_path:
            return
        directory = os.path.dirname(self.state_path) or "."
        try:
            os.makedirs(directory, exist_ok=True)
            payload = {
                "temperament": self.temperament,
                "energy": round(self._energy, 4),
                "valence": round(self._valence, 4),
                "curiosity": round(self._curiosity, 4),
                "updated_at": round(self._updated_at, 3),
                "last_interaction_at": round(self._last_interaction_at, 3),
                "people": self._people,
            }
            fd, tmp_path = tempfile.mkstemp(prefix=".mood_", suffix=".tmp", dir=directory)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, ensure_ascii=False, indent=2)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp_path, self.state_path)
            except Exception:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise
        except OSError:
            # En environnement lecture seule ou sans /data, on fonctionne en mémoire sans crasher.
            pass

    def _advance_locked(self, now):
        elapsed = max(0.0, now - self._updated_at)
        if elapsed <= 0.0:
            return
        te, tv, tc = circadian_targets(now, self.temperament)
        # Retour doux vers l'équilibre circadien
        self._energy = _clamp("energy", te + (self._energy - te) * math.exp(-elapsed / TAU_SEC["energy"]))
        self._valence = _clamp("valence", tv + (self._valence - tv) * math.exp(-elapsed / TAU_SEC["valence"]))
        self._curiosity = _clamp("curiosity", tc + (self._curiosity - tc) * math.exp(-elapsed / TAU_SEC["curiosity"]))
        # En journée, après > 3 h sans échange, la curiosité remonte doucement (sans dépasser 0.78)
        dt = datetime.fromtimestamp(now, tz=PARIS_TZ)
        if 8 <= dt.hour < 21 and self._last_interaction_at > 0.0:
            idle_hours = (now - self._last_interaction_at) / 3600.0
            if idle_hours >= 3.0:
                boost = min(0.18, (idle_hours - 3.0) * 0.03)
                self._curiosity = _clamp("curiosity", max(self._curiosity, min(0.78, tc + boost)))
        self._updated_at = now

    def label(self, now=None):
        """Convertit les 3 axes en label lisible par RestFace (calme, content, joyeux, fatigue, ennuye)."""
        snap = self.snapshot(now)
        e, v, c = snap["energy"], snap["valence"], snap["curiosity"]
        if e <= 0.36:
            return "fatigue"
        if v >= 0.78 and e >= 0.65:
            return "joyeux"
        if v >= 0.68:
            return "content"
        if c >= 0.74 and e >= 0.55:
            return "ennuye"
        return "calme"

    def snapshot(self, now=None):
        """Retourne l'état courant après évolution temporelle."""
        with self._lock:
            t = self._now() if now is None else float(now)
            self._advance_locked(t)
            return {
                "enabled": self.enabled,
                "temperament": self.temperament,
                "energy": round(self._energy, 3),
                "valence": round(self._valence, 3),
                "curiosity": round(self._curiosity, 3),
                "updated_at": round(self._updated_at, 3),
                "last_interaction_at": round(self._last_interaction_at, 3),
                "people_count": len(self._people),
            }

    def full_state(self, now=None):
        """État complet pour GET /v1/mood."""
        with self._lock:
            snap = self.snapshot(now)
            snap["label"] = self.label(now)
            snap["people"] = {
                pid: {
                    "name": info.get("name", pid),
                    "familiarity": round(float(info.get("familiarity", 0.0)), 3),
                    "interactions_count": int(info.get("interactions_count", 0)),
                    "last_seen_at": info.get("last_seen_at", 0.0),
                    "recent_tone": info.get("recent_tone", "neutral"),
                }
                for pid, info in self._people.items()
            }
            return snap

    def robot_mood_payload(self, now=None):
        """Sous-objet 'mood' compact pour GET /v1/robot/pending (InitiativePoller + RuxFace)."""
        snap = self.snapshot(now)
        return {
            "label": self.label(now),
            "energy": snap["energy"],
            "valence": snap["valence"],
            "curiosity": snap["curiosity"],
        }

    def on_interaction(self, person_id=None, name=None, tone="neutral", now=None):
        """Met à jour l'humeur et le profil relationnel suite à un échange vocal."""
        if not self.enabled:
            return self.snapshot(now)
        with self._lock:
            t = self._now() if now is None else float(now)
            self._advance_locked(t)
            tone_key = (tone or "neutral").strip().lower()
            self._energy = _clamp("energy", self._energy + 0.05)
            self._valence = _clamp("valence", self._valence + TONE_VALENCE_DELTA.get(tone_key, 0.01))
            # L'échange satisfait la curiosité pour éviter un robot insistant
            self._curiosity = _clamp("curiosity", self._curiosity - 0.08)

            if person_id:
                pid = str(person_id).strip()
                info = self._people.get(pid, {
                    "name": name or pid,
                    "familiarity": 0.10,
                    "interactions_count": 0,
                    "last_seen_at": 0.0,
                    "recent_tone": "neutral",
                })
                prev_seen = float(info.get("last_seen_at", 0.0))
                if prev_seen > 0.0 and (t - prev_seen) >= 2.0 * 3600.0:
                    # Retrouvailles après > 2 h : petit pic chaleureux
                    self._valence = _clamp("valence", self._valence + 0.05)
                    self._energy = _clamp("energy", self._energy + 0.04)
                fam = float(info.get("familiarity", 0.10))
                info["name"] = name or info.get("name", pid)
                info["familiarity"] = round(min(1.0, fam + 0.03 * (1.0 - fam)), 4)
                info["interactions_count"] = int(info.get("interactions_count", 0)) + 1
                info["last_seen_at"] = round(t, 3)
                info["recent_tone"] = tone_key
                self._people[pid] = info

            self._last_interaction_at = t
            self._save()
            return self.snapshot(t)

    def reset(self, keep_people=True, now=None):
        """Remet l'humeur à l'équilibre circadien du moment."""
        with self._lock:
            t = self._now() if now is None else float(now)
            te, tv, tc = circadian_targets(t, self.temperament)
            self._energy = te
            self._valence = tv
            self._curiosity = tc
            self._updated_at = t
            if not keep_people:
                self._people = {}
            self._save()
            return self.full_state(t)

    def prompt_prefix(self, person_id=None, now=None):
        """Micro-bloc de contexte (~15 tokens) injecté avant le message utilisateur pour nanobot."""
        if not self.enabled or not self.prompt_inject:
            return ""
        with self._lock:
            snap = self.snapshot(now)
            lbl = self.label(now)
            parts = [f"humeur: {lbl}", f"énergie {snap['energy']:.2f}"]
            if person_id and str(person_id) in self._people:
                info = self._people[str(person_id)]
                fam = float(info.get("familiarity", 0.0))
                fam_lbl = "élevée" if fam >= 0.6 else ("moyenne" if fam >= 0.25 else "nouvelle")
                parts.append(f"familiarité {fam_lbl} avec {info.get('name', person_id)}")
            return "[" + ", ".join(parts) + "] "


_engine = None
_engine_guard = threading.Lock()


def engine():
    """Instance singleton du moteur d'humeur pour emo_server."""
    global _engine
    with _engine_guard:
        if _engine is None:
            _engine = MoodEngine()
        return _engine


def set_engine(instance):
    """Pour les tests : remplacer le singleton."""
    global _engine
    with _engine_guard:
        _engine = instance
