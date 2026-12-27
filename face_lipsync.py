"""Simple mouth-shape estimation from text phonemes for RuxFace.

How it works:
1. Convert cleaned text into IPA phonemes using espeak-ng via phonemizer.
2. Find spoken segments from the audio volume envelope (or use total duration).
3. Spread phonemes across spoken segments using average relative durations.
4. Map each phoneme to one of 7 RuxFace mouth shapes while leaving smile alone.
5. Align inline face tags to the same word timeline.

If phonemizer or espeak-ng is missing or fails, callers get lipsync_mode="volume"
and an empty mouth list so the robot falls back to volume-driven mouth motion.
"""

import os
import re

import face_tags

# 7 mouth shapes adapted to RuxFace (mouthOpen, mouthW). Smile stays emotion-driven.
VISEME_PARAMS = {
    "closed": {"mouthOpen": 0.02, "mouthW": 0.90},
    "open": {"mouthOpen": 0.78, "mouthW": 1.00},
    "wide": {"mouthOpen": 0.24, "mouthW": 1.28},
    "round": {"mouthOpen": 0.56, "mouthW": 0.52},
    "fv": {"mouthOpen": 0.12, "mouthW": 1.02},
    "neutral": {"mouthOpen": 0.26, "mouthW": 0.92},
    "silence": {"mouthOpen": 0.0, "mouthW": 0.95},
}

# Relative duration weights (vowels hold longer than consonants).
VISEME_WEIGHT = {
    "closed": 0.85,
    "open": 1.70,
    "wide": 1.50,
    "round": 1.65,
    "fv": 0.95,
    "neutral": 1.00,
    "silence": 1.20,
}

# IPA character sets for French and English phoneme-to-viseme mapping.
CLOSED_IPA = set("pbm")
OPEN_IPA = set("aɑɛœæʌɐ")
WIDE_IPA = set("ieyɪj")
ROUND_IPA = set("oɔuøʊwɥõ")
FV_IPA = set("fv")
SKIP_IPA = set("ˈˌːˑ̩̯̃͡")

WORD_RE = re.compile(r"\S+")
PAUSE_PUNCT_RE = re.compile(r"[.,;:!?…]+$")

_espeak_ready = None


def lipsync_enabled_by_default():
    """Return True only when FACE_LIPSYNC is explicitly turned on in the environment."""
    val = os.environ.get("FACE_LIPSYNC", "0").strip().lower()
    return val in ("1", "true", "yes", "on")


def _init_espeak():
    """Load the bundled espeak-ng library once if phonemizer is installed."""
    global _espeak_ready
    if _espeak_ready is not None:
        return _espeak_ready
    try:
        import espeakng_loader
        from phonemizer.backend.espeak.wrapper import EspeakWrapper

        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        _espeak_ready = True
    except Exception:
        # Try system espeak-ng without espeakng_loader.
        try:
            import phonemizer  # noqa: F401
            _espeak_ready = True
        except Exception:
            _espeak_ready = False
    return _espeak_ready


def phonemize_words(text, lang="fr-fr"):
    """Turn cleaned text into a list of IPA phoneme strings, one per word.

    Returns None when phonemizer/espeak-ng is unavailable or fails so callers
    can safely fall back to volume-based mouth animation.
    """
    words = WORD_RE.findall(text or "")
    if not words or not _init_espeak():
        return None
    try:
        from phonemizer import phonemize

        # Join with a newline so each word maps 1-to-1 to its IPA output.
        joined = "\n".join(words)
        raw = phonemize(
            joined,
            language=lang,
            backend="espeak",
            strip=True,
            preserve_punctuation=True,
            njobs=1,
        )
        lines = raw.splitlines()
        if len(lines) == len(words):
            return lines
        # Fallback: split by spaces if espeak collapsed newlines.
        pieces = raw.split()
        if pieces:
            return pieces
        return None
    except Exception:
        return None


def ipa_to_visemes(ipa_word):
    """Convert one word's IPA string into a list of viseme shape names."""
    shapes = []
    for ch in ipa_word:
        if ch in SKIP_IPA or ch.isspace():
            continue
        if ch in ".,;:!?…":
            shapes.append("silence")
        elif ch in CLOSED_IPA:
            shapes.append("closed")
        elif ch in OPEN_IPA:
            shapes.append("open")
        elif ch in WIDE_IPA:
            shapes.append("wide")
        elif ch in ROUND_IPA:
            shapes.append("round")
        elif ch in FV_IPA:
            shapes.append("fv")
        elif ch.isalpha():
            shapes.append("neutral")
    return shapes or ["neutral"]


def find_spoken_segments(envelope, window_ms=40, threshold=0.08, merge_gap_ms=80):
    """Locate spoken [start_ms, end_ms] intervals from an RMS volume envelope.

    Tiny silent dips shorter than merge_gap_ms are merged so syllables inside
    one phrase stay together.
    """
    if not envelope:
        return []
    raw_segments = []
    start = None
    for idx, level in enumerate(envelope):
        active = float(level) >= threshold
        if active and start is None:
            start = idx * window_ms
        elif not active and start is not None:
            raw_segments.append([start, idx * window_ms])
            start = None
    if start is not None:
        raw_segments.append([start, len(envelope) * window_ms])
    if not raw_segments:
        return []
    merged = [raw_segments[0]]
    for seg_start, seg_end in raw_segments[1:]:
        if seg_start - merged[-1][1] <= merge_gap_ms:
            merged[-1][1] = seg_end
        else:
            merged.append([seg_start, seg_end])
    return [(s, e) for s, e in merged if e > s]


def _estimate_duration_ms(clean_text, envelope=None, window_ms=40):
    """Guess speech duration in ms when the caller did not supply one."""
    if envelope:
        return max(200, len(envelope) * int(window_ms))
    chars = len(clean_text or "")
    return max(400, chars * 72)


def _map_fraction_to_segments(fraction, segments, total_duration_ms):
    """Convert a 0..1 progress fraction into a timestamp inside spoken segments."""
    frac = max(0.0, min(1.0, float(fraction)))
    if not segments:
        return int(round(frac * total_duration_ms))
    spoken_total = sum(e - s for s, e in segments)
    if spoken_total <= 0:
        return int(round(frac * total_duration_ms))
    target = frac * spoken_total
    acc = 0.0
    for start, end in segments:
        span = end - start
        if acc + span >= target:
            return int(round(start + (target - acc)))
        acc += span
    return int(round(segments[-1][1]))


def build_face_plan(
    text,
    duration_ms=None,
    envelope=None,
    window_ms=40,
    lang="fr-fr",
    auto_markup=True,
    lipsync=None,
):
    """Build a timed plan of face cues and optional mouth shapes for one reply.

    - Parses inline face tags (with optional local auto-markup, Option C).
    - If lipsync is enabled and phonemization succeeds, estimates timed mouth
      visemes over the spoken segments detected from envelope (or duration_ms).
    - Otherwise returns mouth=[] and lipsync_mode="volume" as a clean fallback.
    """
    use_lipsync = lipsync_enabled_by_default() if lipsync is None else bool(lipsync)
    parsed = face_tags.parse_face_tags(text or "", auto_markup=auto_markup)
    clean_text = parsed["clean_text"]
    total_ms = int(duration_ms) if duration_ms is not None and int(duration_ms) > 0 else _estimate_duration_ms(clean_text, envelope, window_ms)
    segments = find_spoken_segments(envelope, window_ms=window_ms) if envelope else [(0, total_ms)]
    if not segments:
        segments = [(0, total_ms)]

    mouth_events = []
    word_start_ms = {}
    lipsync_mode = "volume"

    if use_lipsync and clean_text:
        ipa_words = phonemize_words(clean_text, lang=lang)
        if ipa_words:
            # Build flat list of (word_index, shape, weight).
            items = []
            for w_idx, ipa in enumerate(ipa_words):
                visemes = ipa_to_visemes(ipa)
                for shape in visemes:
                    items.append((w_idx, shape, VISEME_WEIGHT.get(shape, 1.0)))
            total_weight = sum(w for _, _, w in items) or 1.0
            acc_weight = 0.0
            last_shape = None
            for w_idx, shape, weight in items:
                at_ms = _map_fraction_to_segments(acc_weight / total_weight, segments, total_ms)
                if w_idx not in word_start_ms:
                    word_start_ms[w_idx] = at_ms
                if shape != last_shape:
                    mouth_events.append({
                        "at_ms": at_ms,
                        "shape": shape,
                        "params": dict(VISEME_PARAMS[shape]),
                    })
                    last_shape = shape
                acc_weight += weight
            # Close mouth cleanly at the end of speech.
            end_ms = segments[-1][1] if segments else total_ms
            if not mouth_events or mouth_events[-1]["shape"] != "silence":
                mouth_events.append({
                    "at_ms": int(end_ms),
                    "shape": "silence",
                    "params": dict(VISEME_PARAMS["silence"]),
                })
            lipsync_mode = "phonemes"

    # Place each face cue at the estimated start time of the word that follows it.
    text_len = max(1, len(clean_text))
    timed_cues = []
    for cue in parsed["cues"]:
        w_idx = cue["word_index"]
        if w_idx in word_start_ms:
            at_ms = word_start_ms[w_idx]
        else:
            at_ms = _map_fraction_to_segments(cue["char_index"] / text_len, segments, total_ms)
        entry = {"at_ms": int(at_ms), "tag": cue["tag"]}
        if "code" in cue:
            entry["code"] = cue["code"]
        if "params" in cue:
            entry["params"] = cue["params"]
        if "hold_ms" in cue:
            entry["hold_ms"] = cue["hold_ms"]
        timed_cues.append(entry)

    return {
        "clean_text": clean_text,
        "tagged_text": parsed["tagged_text"],
        "duration_ms": total_ms,
        "lipsync_mode": lipsync_mode,
        "cues": timed_cues,
        "mouth": mouth_events,
    }
