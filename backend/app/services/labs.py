"""Deterministic lab-report analysis.

For every extracted row the engine: identifies the test, normalises units,
chooses the reference range (the one printed on the report wins, then the
built-in adult range for the person's sex) and classifies the value as
low / normal / high. No AI is involved in any of those decisions.
"""
from __future__ import annotations

import difflib
import re
from datetime import date

from ..data.labs_data import CATALOG, CATALOG_BY_ID, UNIT_SYNONYMS
from ..security import clean_text

_DROP_WORDS = {"serum", "plasma", "level", "levels", "test", "value", "blood test"}
_UNIT_MAP = {k.replace(" ", "").replace("µ", "u").replace("μ", "u"): v for k, v in UNIT_SYNONYMS.items()}


def norm_name(name: str) -> str:
    text = re.sub(r"[^a-z0-9]+", " ", clean_text(name, 80).lower())
    return " ".join(w for w in text.split() if w not in _DROP_WORDS)


_INDEX: dict[str, str] = {}
for _t in CATALOG:
    for _alias in _t["aliases"] + [_t["name"]]:
        _INDEX[norm_name(_alias)] = _t["id"]
_FUZZY_KEYS = [k for k in _INDEX if len(k) >= 7]


def match_test(name: str) -> tuple[dict | None, str]:
    key = norm_name(name)
    if not key:
        return None, "none"
    if key in _INDEX:
        return CATALOG_BY_ID[_INDEX[key]], "exact"
    if len(key) >= 7:
        near = difflib.get_close_matches(key, _FUZZY_KEYS, n=1, cutoff=0.88)
        if near:
            return CATALOG_BY_ID[_INDEX[near[0]]], "fuzzy"
    return None, "none"


def normalize_unit(unit: str | None) -> str:
    if not unit:
        return ""
    u = clean_text(unit, 30).lower().replace("µ", "u").replace("μ", "u").replace("³", "3").replace(" ", "")
    return _UNIT_MAP.get(u, u)


_NUM = r"\d[\d,]*(?:\.\d+)?"


def _f(s: str) -> float:
    return float(s.replace(",", ""))


def parse_value(text: str | None) -> tuple[str | None, float | None]:
    """'<0.5' -> ('<', 0.5); '11,800' -> (None, 11800.0); 'Positive' -> (None, None)"""
    if text is None:
        return None, None
    t = clean_text(text, 30)
    m = re.match(rf"^\s*(<=|>=|<|>|≤|≥)?\s*({_NUM})", t)
    if not m:
        return None, None
    q = {"≤": "<=", "≥": ">="}.get(m.group(1), m.group(1))
    return q, _f(m.group(2))


def parse_range(text: str | None) -> tuple[float | None, float | None] | None:
    """Parse a printed reference range such as '13.0 - 17.0', '<100', 'up to 5'."""
    if not text:
        return None
    t = clean_text(text, 40).lower()
    m = re.search(rf"(-?{_NUM})\s*(?:-|–|—|to)\s*(-?{_NUM})", t)
    if m:
        lo, hi = _f(m.group(1)), _f(m.group(2))
        return (lo, hi) if lo <= hi else None
    m = re.search(rf"(?:<=|<|≤|up\s*to|upto|less\s+than|below)\s*({_NUM})", t)
    if m:
        return (None, _f(m.group(1)))
    m = re.search(rf"(?:>=|>|≥|above|greater\s+than|more\s+than|at\s+least)\s*({_NUM})", t)
    if m:
        return (_f(m.group(1)), None)
    return None


def to_canonical(test: dict, value: float, unit: str | None) -> tuple[float | None, str | None]:
    """Convert to the catalogue unit. Returns (value, note)."""
    key = normalize_unit(unit)
    if not key:
        # No unit printed: assume the usual one, with one common exception —
        # counts written per microlitre (e.g. 11800, 250000).
        if "/ul" in test["conv"] and value > (500 if test["id"] != "rbc" else 100):
            f, o = test["conv"]["/ul"]
            return value * f + o, "unit_assumed"
        return value, "unit_assumed"
    if key in test["conv"]:
        f, o = test["conv"][key]
        return value * f + o, None
    return None, "unit_unrecognized"


def builtin_range(test: dict, sex: str | None, age: int | None) -> tuple[tuple | None, str | None]:
    if age is not None and age < 18:
        return None, "child_ranges_not_supported"
    ref = test["ref"]
    if isinstance(ref, dict):
        if sex in ref:
            return ref[sex], None
        lows = [r[0] for r in ref.values() if r[0] is not None]
        highs = [r[1] for r in ref.values() if r[1] is not None]
        return (min(lows) if lows else None, max(highs) if highs else None), "sex_not_set_wider_range"
    return ref, None


def _classify(v: float, qualifier: str | None, lo: float | None, hi: float | None) -> str:
    if qualifier in ("<", "<="):
        if hi is not None and v <= hi and (lo is None or lo <= 0):  # values cannot go below zero
            return "normal"
        return "unclassified"
    if qualifier in (">", ">="):
        if lo is not None and v >= lo and hi is None:
            return "normal"
        return "unclassified"
    if lo is not None and v < lo:
        return "low"
    if hi is not None and v > hi:
        return "high"
    return "normal"


def _age(profile: dict) -> int | None:
    y = profile.get("birth_year")
    return date.today().year - y if isinstance(y, int) else None


def analyze_tests(rows: list[dict], profile: dict | None = None, report_sex: str | None = None) -> list[dict]:
    profile = profile or {}
    sex = profile.get("sex") if profile.get("sex") in ("male", "female") else report_sex
    age = _age(profile)
    out: list[dict] = []
    for idx, row in enumerate(rows, start=1):
        written = clean_text(row.get("name"), 80)
        if not written:
            continue
        test, how = match_test(written)
        qualifier, value = parse_value(row.get("value"))
        unit_written = clean_text(row.get("unit"), 20) or None
        notes: list[str] = []
        entry = {
            "id": f"t{idx}", "name_as_written": written, "test_id": test["id"] if test else None,
            "name": test["name"] if test else written, "group": test["group"] if test else "Other",
            "match": how, "value_text": clean_text(row.get("value"), 30), "value": value,
            "qualifier": qualifier, "unit": unit_written, "canonical_unit": test["unit"] if test else None,
            "canonical_value": None,
            "range": {"low": None, "high": None, "unit": None, "source": None},
            "status": "non_numeric", "urgent": False, "notes": notes,
            "measures_en": test["measures"] if test else None, "meaning_en": None,
        }
        if how == "fuzzy":
            notes.append("name_approximate")
        if not test:
            notes.append("not_in_catalog")
        if value is None:
            out.append(entry)
            continue

        canon, conv_note = (to_canonical(test, value, unit_written) if test else (None, None))
        if conv_note:
            notes.append(conv_note)
        entry["canonical_value"] = round(canon, 4) if canon is not None else None

        printed = parse_range(row.get("reference_range"))
        if printed:
            lo, hi = printed
            entry["range"] = {"low": lo, "high": hi, "unit": unit_written, "source": "report"}
            notes.append("range_from_report")
            entry["status"] = _classify(value, qualifier, lo, hi)
        elif test and canon is not None:
            rng, rnote = builtin_range(test, sex, age)
            if rnote:
                notes.append(rnote)
            if rng:
                lo, hi = rng
                entry["range"] = {"low": lo, "high": hi, "unit": test["unit"], "source": "catalog"}
                entry["status"] = _classify(canon, qualifier, lo, hi)
            else:
                entry["status"] = "unclassified"
            if age is None and rng:
                notes.append("adult_ranges_assumed")
        else:
            entry["status"] = "unclassified"

        # Values that usually need prompt medical attention (uses the converted value).
        if test and test.get("crit") and canon is not None and qualifier is None:
            clo, chi = test["crit"]
            if (clo is not None and canon < clo) or (chi is not None and canon > chi):
                entry["urgent"] = True
        if test and entry["status"] == "low":
            entry["meaning_en"] = test["low"]
        elif test and entry["status"] == "high":
            entry["meaning_en"] = test["high"]
        out.append(entry)
    return out


def summarize(tests: list[dict]) -> dict:
    counts = {"total": len(tests), "normal": 0, "low": 0, "high": 0, "urgent": 0, "unclassified": 0}
    for t in tests:
        if t["status"] in ("normal", "low", "high"):
            counts[t["status"]] += 1
        else:
            counts["unclassified"] += 1
        if t["urgent"]:
            counts["urgent"] += 1
    return counts
