"""Localisation of *catalogue* text (what a medicine is for, what a lab value can
mean, interaction advice) into the ten supported languages.

Order of lookup: built-in static text -> shared cache table -> AI translation.
If none is available the English text is returned and flagged, so the app
degrades gracefully instead of failing. No personal data is ever translated
or cached here.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Iterable

from sqlalchemy.orm import Session

from ..config import LANGUAGES
from ..data.drugs_data import STATIC_TRANSLATIONS
from ..models import TranslationCache
from ..security import clean_text
from .drugs import join_purposes
from .extraction import Extractor, ExtractionError

log = logging.getLogger("medimitra.translate")
BATCH = 30


def _key(language: str, text: str) -> str:
    return hashlib.sha256(f"{language}\x00{text}".encode()).hexdigest()


def _is_untranslated(source: str, out: str) -> bool:
    """A sentence that comes back as the same English is a failed translation, not a translation.
    (Short names and abbreviations such as "INR" may legitimately stay as they are.)"""
    if len(source.split()) < 3:
        return False
    return out.strip().lower() == source.strip().lower()


def _valid(source: str, out: str | None) -> str | None:
    if not isinstance(out, str):
        return None
    cleaned = clean_text(out, 1500)
    if not cleaned or len(cleaned) > max(300, 6 * len(source)) or _is_untranslated(source, cleaned):
        return None
    return cleaned


COOLDOWN_S = 45.0


class Translator:
    def __init__(self, provider: Extractor | None) -> None:
        self._provider = provider
        self._down_until = 0.0   # after a total failure, skip the AI briefly instead of making every page wait

    def translate(self, db: Session, texts: Iterable[str], language: str) -> tuple[dict[str, str], dict]:
        """Return ({english: localised}, meta). Texts not translated map to themselves."""
        unique = list(dict.fromkeys(t for t in texts if t))
        result = {t: t for t in unique}
        meta = {"language": language, "requested": len(unique), "translated": 0, "missing": 0}
        if language == "English" or language not in LANGUAGES or not unique:
            meta["translated"] = len(unique) if language == "English" else 0
            return result, meta

        todo = []
        for t in unique:
            static = STATIC_TRANSLATIONS.get(t, {}).get(language)
            if static:
                result[t] = static
                meta["translated"] += 1
            else:
                todo.append(t)

        if todo:
            keys = {t: _key(language, t) for t in todo}
            rows = db.query(TranslationCache).filter(TranslationCache.key.in_(list(keys.values()))).all()
            cached = {r.key: r.translated for r in rows}
            todo2 = []
            for t in todo:
                hit = cached.get(keys[t])
                if hit and not _is_untranslated(t, hit):   # ignore bad entries saved by older versions
                    result[t] = hit
                    meta["translated"] += 1
                else:
                    todo2.append(t)
            todo = todo2

        if todo and self._provider is not None and time.monotonic() >= self._down_until:
            for i in range(0, len(todo), BATCH):
                chunk = todo[i:i + BATCH]
                try:
                    outs = self._provider.batch_translate(chunk, language)
                except ExtractionError:
                    log.warning("translation provider unavailable; pausing for %d s", int(COOLDOWN_S))
                    self._down_until = time.monotonic() + COOLDOWN_S
                    break
                except Exception as exc:  # noqa: BLE001
                    log.warning("translation failed: %s", type(exc).__name__)
                    break
                accepted = 0
                for src, out in zip(chunk, outs):
                    good = _valid(src, out)
                    if good:
                        result[src] = good
                        meta["translated"] += 1
                        accepted += 1
                        db.merge(TranslationCache(key=_key(language, src), language=language,
                                                  source_text=src, translated=good))
                db.commit()
                if accepted < len(chunk):
                    log.warning("translation to %s: %d of %d texts accepted", language, accepted, len(chunk))
        meta["missing"] = meta["requested"] - meta["translated"]
        return result, meta


def localize(analysis: dict, language: str, translator: Translator, db: Session) -> tuple[dict, dict]:
    """Return a copy of `analysis` with `purpose`, `title`, `description`, `recommendation`,
    `measures` and `meaning` filled in for `language` (English fallback)."""
    texts: list[str] = []
    for m in analysis.get("medicines", []):
        texts.append(m.get("purpose_en") or "")
        texts += [p["text_en"] for p in m.get("purpose_parts", [])]
    for w in analysis.get("warnings", []):
        texts += [w["title_en"], w["description_en"], w["recommendation_en"]]
    for t in analysis.get("tests", []):
        texts += [t.get("measures_en") or "", t.get("meaning_en") or ""]
        if t.get("test_id"):
            texts.append(t["name"])      # catalogue test names ("White blood cell count")
    mapping, meta = translator.translate(db, texts, language)

    out = {**analysis, "medicines": [], "warnings": [], "tests": []}
    for m in analysis.get("medicines", []):
        parts = m.get("purpose_parts") or []
        if parts:  # build combination text from per-ingredient sentences, so every sentence can be cached
            bits = [mapping.get(p["text_en"], p["text_en"]) for p in parts]
            purpose = bits[0] if len(parts) == 1 else join_purposes([(p["name"], b) for p, b in zip(parts, bits)])
        else:
            purpose = mapping.get(m.get("purpose_en") or "", None) or None
        out["medicines"].append({**m, "purpose": purpose})
    for w in analysis.get("warnings", []):
        out["warnings"].append({**w, "title": mapping[w["title_en"]],
                                "description": mapping[w["description_en"]],
                                "recommendation": mapping[w["recommendation_en"]]})
    for t in analysis.get("tests", []):
        out["tests"].append({**t, "measures": mapping.get(t.get("measures_en") or "", None) or None,
                             "meaning": mapping.get(t.get("meaning_en") or "", None) or None,
                             "name_local": mapping.get(t["name"], t["name"]) if t.get("test_id") else t["name"]})
    return out, meta


# ---------------------------------------------------------------- ready-made sample translations
SAMPLE_FILE = Path(__file__).resolve().parent.parent / "data" / "sample_translations.json"


def seed_sample_translations(session_factory=None, path: Path = SAMPLE_FILE) -> int:
    """Load the translations of the built-in sample (made once with `scripts/bake_sample_translations.py`)
    into the cache, so the sample reads in every language without any AI key. Returns how many were added."""
    if not path.is_file():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("sample translations file is unreadable; skipped")
        return 0
    if session_factory is None:
        from ..database import SessionLocal as session_factory   # noqa: N813
    added = 0
    with session_factory() as db:
        for language, pairs in data.items():
            if language not in LANGUAGES or language == "English" or not isinstance(pairs, dict):
                continue
            for source, out in pairs.items():
                if not isinstance(source, str) or not isinstance(out, str):
                    continue
                good = _valid(source, out)
                key = _key(language, source)
                if good and db.get(TranslationCache, key) is None:
                    db.add(TranslationCache(key=key, language=language, source_text=source, translated=good))
                    added += 1
        db.commit()
    return added
