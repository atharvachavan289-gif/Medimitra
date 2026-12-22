"""Translate the built-in sample once, with your AI key, and save the result in the repo.

    python scripts/bake_sample_translations.py

After this the public demo shows the sample in all 10 languages without needing any AI key or
spending any quota. It uses a throw-away in-memory database, so only the sample's catalogue text
(medicine purposes, lab explanations, warnings) is saved - never anything personal.
Review the output with someone who reads these languages before you present it as verified.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.config import LANGUAGES, get_settings  # noqa: E402
from app.database import Base  # noqa: E402
from app.models import TranslationCache  # noqa: E402
from app.services.analysis import analyze_document  # noqa: E402
from app.services.demo import SAMPLE_ROWS  # noqa: E402
from app.services.extraction import build_extractor  # noqa: E402
from app.services.translate import SAMPLE_FILE, Translator, localize  # noqa: E402


def bake(provider, languages=None, sexes=(None, "male", "female"), tries: int = 3) -> tuple[dict, dict]:
    """Returns ({language: {english: translated}}, {language: texts_still_missing})."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    from app import models  # noqa: F401

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    missing: dict[str, int] = {}
    for language in languages or [l for l in LANGUAGES if l != "English"]:
        for sex in sexes:
            analysis = analyze_document(SAMPLE_ROWS, {"name": "Sample", "sex": sex, "birth_year": None, "allergies": []})
            for attempt in range(tries):
                with factory() as db:
                    _, meta = localize(analysis, language, Translator(provider), db)
                if not meta["missing"]:
                    break
            missing[language] = max(missing.get(language, 0), meta["missing"])
    out: dict[str, dict[str, str]] = {}
    with factory() as db:
        for row in db.query(TranslationCache).order_by(TranslationCache.language, TranslationCache.source_text):
            out.setdefault(row.language, {})[row.source_text] = row.translated
    return out, missing


def main() -> int:
    settings = get_settings()
    if not settings.ai_configured:
        print("No AI key found. Put GEMINI_API_KEY (and, if needed, GEMINI_MODELS) in backend/.env first; run check_ai.py to test.")
        return 1
    data, missing = bake(build_extractor(settings))
    for language in data:
        print("  %-10s %3d texts%s" % (language, len(data[language]),
                                        "   (%d still missing)" % missing[language] if missing.get(language) else ""))
    if any(missing.values()):
        print("\nSome texts could not be translated. Run it again in a few minutes (the AI may be busy).")
        return 1
    SAMPLE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("\nSaved", SAMPLE_FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
