"""Inline face tags for RuxFace: parsing, validation, and local auto-markup.

Tags use square brackets with a colon so existing speech cleanup removes them
before text-to-speech, for example:
  [face:love], [eyes:close], [eye:right:close], [wink:left],
  [cheeks:on], [cheeks:0.5], [look:left], [eyes:blink]

Option C policy: local rules can insert default tags on matching phrases, while
valid tags written by the language model are kept as-is. Any unknown or invalid
colon tag is ignored and removed from the spoken text.
"""

import re

# Named expressions matching GeeUIVoice FaceCodes and RuxFace presets.
FACE_NAME_TO_CODE = {
    "neutral": "h0059",
    "idle": "h0059",
    "happy": "h0020",
    "joy": "h0020",
    "sad": "h0119",
    "angry": "h0001",
    "fear": "h0133",
    "scared": "h0133",
    "surprise": "h0046",
    "surprised": "h0046",
    "disgust": "h0033",
    "disgusted": "h0033",
    "love": "h0027",
    "heart": "h0116",
    "laugh": "h0006",
    "wink": "h0036",
    "cry": "h0010",
    "crying": "h0010",
    "thinking": "h0181",
    "sleepy": "h0039",
    "cold": "h0051",
    "hot": "h0099",
    "pout": "h0058",
    "dizzy": "h0011",
    "embarrassed": "h0003",
    "perplexed": "h0009",
    "listening": "h0347",
}

FACE_CODE_RE = re.compile(r"^h\d{4}$")

# Matches any bracket tag containing a colon (e.g. [face:love], [eye:right:close], [bad:tag]).
COLON_TAG_RE = re.compile(r"\[([a-zA-Z0-9_]+):([^\]\s]+)\]")

# Matches leading or standalone non-colon tags already used by GeeUIVoice/robot-ws.
KNOWN_BARE_TAG_RE = re.compile(
    r"\[(neutral|happy|sad|angry|fear|surprise|disgust|disgusted|photo|home|delegate)\]",
    re.IGNORECASE,
)

# Robot action prefixes handled elsewhere in robot_channel.py (not face tags).
ROBOT_ACTION_PREFIXES = {"move", "volume", "light", "oubli"}

# Allowed numeric face parameters and their safe (min, max) bounds.
FLOAT_PARAM_BOUNDS = {
    "eyeL": (0.0, 1.0),
    "eyeR": (0.0, 1.0),
    "blush": (0.0, 1.0),
    "lookX": (-1.0, 1.0),
    "lookY": (-1.0, 1.0),
    "mouthOpen": (0.0, 1.2),
    "mouthSmile": (-1.0, 1.0),
    "mouthW": (0.2, 1.5),
    "happy": (0.0, 1.0),
    "brows": (0.0, 1.0),
    "level": (0.0, 1.0),
}

ALLOWED_MOUTHS = {
    "neutral", "smile", "grin", "o", "sad", "flat", "small", "yawn",
    "closed", "open", "wide", "round", "fv", "silence",
}

ALLOWED_ACTIONS = {"yawn", "wink", "wink_left", "blink", "raise"}

ALLOWED_PRESETS = {
    "idle", "listening", "thinking", "speaking", "happy", "surprised", "sad",
    "sleepy", "angry", "scared", "dizzy", "coaching", "yawn", "laugh", "love",
    "embarrassed", "perplexed", "resigned", "disgust", "wink", "cold", "hot",
    "pout", "crying", "heart", "shy", "waiting", "thinking_alt",
}

# Local auto-markup rules: (regex, tag_to_insert).
# Rules never change the spoken words; they only insert a tag right before a match.
AUTO_MARKUP_RULES = [
    (re.compile(r"\b(chut|secret|secrets)\b", re.IGNORECASE), "[eye:right:close]"),
    (re.compile(r"\bclin\s+d['’]œil\b|\bwink\b", re.IGNORECASE), "[wink:right]"),
    (re.compile(r"\b(je\s+rougis|rougir|timide|gêné|gênée|embarrassé|blush)\b", re.IGNORECASE), "[cheeks:on]"),
    (re.compile(r"\b(hi\s*hi|ha\s*ha|hé\s*hé|mdr)\b", re.IGNORECASE), "[face:laugh]"),
    (re.compile(r"\b(je\s+t['’]aime|adorable|coup\s+de\s+cœur)\b", re.IGNORECASE), "[face:love]"),
    (re.compile(r"\b(bonne\s+nuit|dodo|endormi|endormie)\b", re.IGNORECASE), "[eyes:close]"),
    (re.compile(r"\bregarde\s+à\s+gauche\b", re.IGNORECASE), "[look:left]"),
    (re.compile(r"\bregarde\s+à\s+droite\b", re.IGNORECASE), "[look:right]"),
    (re.compile(r"\bregarde\s+en\s+haut\b", re.IGNORECASE), "[look:up]"),
    (re.compile(r"\bregarde\s+en\s+bas\b", re.IGNORECASE), "[look:down]"),
]


def validate_face_params(raw):
    """Check and bound a dictionary of fine RuxFace parameters.

    Raises ValueError if the input is not a non-empty dict or if any parameter
    name or value is outside its safe range.
    """
    if not isinstance(raw, dict) or not raw:
        raise ValueError("params doit être un objet non vide")
    clean = {}
    for key, value in raw.items():
        if key in FLOAT_PARAM_BOUNDS:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"paramètre {key} invalide")
            lo, hi = FLOAT_PARAM_BOUNDS[key]
            num = float(value)
            if num < lo or num > hi:
                raise ValueError(f"paramètre {key} hors limites ({lo}..{hi})")
            clean[key] = round(num, 4)
        elif key == "mouth":
            name = str(value or "").strip().lower()
            if name not in ALLOWED_MOUTHS:
                raise ValueError(f"forme de bouche inconnue: {name}")
            clean[key] = name
        elif key == "action":
            name = str(value or "").strip().lower()
            if name not in ALLOWED_ACTIONS:
                raise ValueError(f"action visage inconnue: {name}")
            clean[key] = name
        elif key == "preset":
            name = str(value or "").strip().lower()
            if name not in ALLOWED_PRESETS:
                raise ValueError(f"preset visage inconnu: {name}")
            clean[key] = name
        else:
            raise ValueError(f"paramètre visage inconnu: {key}")
    return clean


def decode_face_tag(prefix, arg):
    """Convert one [prefix:arg] tag into a cue dict, or None if invalid.

    Returns a dict with optional keys: 'code' (hNNNN), 'params' (dict), and
    'hold_ms' (int). Returns None when the tag is unknown or out of range.
    """
    kind = (prefix or "").strip().lower()
    val = (arg or "").strip().lower()
    if kind == "face":
        if FACE_CODE_RE.match(val):
            return {"code": val}
        code = FACE_NAME_TO_CODE.get(val)
        if code:
            return {"code": code}
        return None
    if kind == "eyes":
        if val == "close":
            return {"params": {"eyeL": 0.0, "eyeR": 0.0}, "hold_ms": 1200}
        if val == "open":
            return {"params": {"eyeL": 1.0, "eyeR": 1.0}}
        if val == "half":
            return {"params": {"eyeL": 0.45, "eyeR": 0.45}, "hold_ms": 1200}
        if val == "blink":
            return {"params": {"action": "blink"}}
        return None
    if kind == "eye":
        parts = val.split(":")
        if len(parts) != 2:
            return None
        side, state = parts
        if side not in ("left", "right"):
            return None
        key = "eyeL" if side == "left" else "eyeR"
        if state == "close":
            return {"params": {key: 0.0}, "hold_ms": 900}
        if state == "open":
            return {"params": {key: 1.0}}
        if state == "half":
            return {"params": {key: 0.45}, "hold_ms": 900}
        return None
    if kind == "wink":
        if val == "right":
            return {"params": {"action": "wink"}}
        if val == "left":
            return {"params": {"action": "wink_left"}}
        return None
    if kind == "cheeks":
        if val == "on":
            return {"params": {"blush": 0.8}, "hold_ms": 1800}
        if val == "off":
            return {"params": {"blush": 0.0}}
        try:
            amount = float(val)
        except ValueError:
            return None
        if 0.0 <= amount <= 1.0:
            out = {"params": {"blush": round(amount, 4)}}
            if amount > 0.0:
                out["hold_ms"] = 1800
            return out
        return None
    if kind == "look":
        if val == "left":
            return {"params": {"lookX": -0.75, "lookY": 0.0}, "hold_ms": 1200}
        if val == "right":
            return {"params": {"lookX": 0.75, "lookY": 0.0}, "hold_ms": 1200}
        if val == "up":
            return {"params": {"lookX": 0.0, "lookY": -0.65}, "hold_ms": 1200}
        if val == "down":
            return {"params": {"lookX": 0.0, "lookY": 0.65}, "hold_ms": 1200}
        if val == "center":
            return {"params": {"lookX": 0.0, "lookY": 0.0}}
        return None
    return None


def apply_auto_markup(text):
    """Insert default face tags on matching cues without changing any spoken word.

    If a face tag is already placed right before the matched word (for example
    written by the language model), no duplicate tag is inserted.
    """
    if not text:
        return ""
    # Record all existing [...] tag spans so rules never match inside a tag.
    tag_spans = [(m.start(), m.end()) for m in re.finditer(r"\[[^\]]*\]", text)]
    insertions = []
    for pattern, tag in AUTO_MARKUP_RULES:
        for match in pattern.finditer(text):
            pos = match.start()
            if any(s <= pos < e for s, e in tag_spans):
                continue
            # Skip if a bracket tag already sits right before this word.
            before = text[:pos].rstrip()
            if before.endswith("]"):
                continue
            insertions.append((pos, tag))
    if not insertions:
        return text
    # Deduplicate same position and apply from right to left to preserve offsets.
    seen_pos = set()
    ordered = []
    for pos, tag in sorted(insertions, key=lambda item: item[0], reverse=True):
        if pos in seen_pos:
            continue
        seen_pos.add(pos)
        ordered.append((pos, tag))
    out = text
    for pos, tag in ordered:
        out = out[:pos] + tag + " " + out[pos:]
    return out


def parse_face_tags(text, auto_markup=True):
    """Extract valid inline face cues and return clean text ready for speech.

    Every colon tag (valid or invalid) and known bare tag is stripped from
    clean_text so text-to-speech never reads brackets aloud. Each cue records
    its character and word position in clean_text so timing can align it with
    the word that follows it.
    """
    source = apply_auto_markup(text or "") if auto_markup else (text or "")
    # Remove known bare tags like [happy], [photo], [home] first.
    source = KNOWN_BARE_TAG_RE.sub("", source)

    cues = []
    clean_parts = []
    cursor = 0
    clean_len = 0

    for match in COLON_TAG_RE.finditer(source):
        chunk = source[cursor:match.start()]
        if chunk:
            clean_parts.append(chunk)
            clean_len += len(chunk)
        prefix = match.group(1)
        arg = match.group(2)
        if prefix.lower() not in ROBOT_ACTION_PREFIXES:
            decoded = decode_face_tag(prefix, arg)
            if decoded is not None:
                cues.append({
                    "tag": match.group(0),
                    "raw_offset": clean_len,
                    **decoded,
                })
        cursor = match.end()

    tail = source[cursor:]
    if tail:
        clean_parts.append(tail)

    raw_clean = "".join(clean_parts)
    # Normalize whitespace while tracking updated character and word positions.
    clean_text, offset_map = _normalize_spaces_with_map(raw_clean)
    words = _word_spans(clean_text)

    normalized_cues = []
    for cue in cues:
        mapped_char = offset_map[min(cue["raw_offset"], len(offset_map) - 1)] if offset_map else 0
        word_index = _word_index_for_char(words, mapped_char)
        entry = {
            "tag": cue["tag"],
            "char_index": mapped_char,
            "word_index": word_index,
        }
        if "code" in cue:
            entry["code"] = cue["code"]
        if "params" in cue:
            entry["params"] = cue["params"]
        if "hold_ms" in cue:
            entry["hold_ms"] = cue["hold_ms"]
        normalized_cues.append(entry)

    return {
        "tagged_text": source.strip(),
        "clean_text": clean_text,
        "cues": normalized_cues,
    }


def _normalize_spaces_with_map(text):
    """Collapse repeated spaces and trim edges while mapping old offsets to new ones."""
    out = []
    offset_map = [0] * (len(text) + 1)
    in_space = True
    for i, ch in enumerate(text):
        offset_map[i] = len(out)
        if ch.isspace():
            if not in_space:
                out.append(" ")
                in_space = True
        else:
            out.append(ch)
            in_space = False
    if out and out[-1] == " ":
        out.pop()
    offset_map[len(text)] = len(out)
    return "".join(out), offset_map


def _word_spans(text):
    """Return (start, end) character spans for each spoken word in text."""
    return [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]


def _word_index_for_char(spans, char_index):
    """Find the index of the word at or immediately after char_index."""
    for idx, (start, end) in enumerate(spans):
        if char_index <= start or (start <= char_index < end):
            return idx
    return len(spans)
