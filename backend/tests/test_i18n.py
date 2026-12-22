"""The UI strings live in the frontend; every language must be complete and consistent."""
import json
import re
from pathlib import Path

from app.config import LANGUAGES

STRINGS = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n" / "strings.json").read_text("utf-8"))
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def test_every_backend_language_has_ui_strings():
    assert set(STRINGS) == set(LANGUAGES)


def test_all_languages_have_identical_keys():
    english = set(STRINGS["English"])
    for lang, table in STRINGS.items():
        assert set(table) == english, f"{lang}: missing {english - set(table)} extra {set(table) - english}"


def test_no_empty_strings_and_placeholders_match_english():
    for lang, table in STRINGS.items():
        for key, text in table.items():
            assert text.strip(), f"{lang}.{key} is empty"
            assert set(PLACEHOLDER.findall(text)) == set(PLACEHOLDER.findall(STRINGS["English"][key])), f"{lang}.{key}"


def test_native_languages_are_really_translated():
    for lang, table in STRINGS.items():
        if lang == "English":
            continue
        same = [k for k, v in table.items() if v == STRINGS["English"][k]]
        assert not same, f"{lang} still has English text for {same}"
