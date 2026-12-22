"""Turns prescription shorthand ("1-0-1", "BD", "after food x 5 days") into a
structured schedule. Pure functions, no AI, fully unit-tested."""
from __future__ import annotations

import re

from ..security import clean_text

SLOTS_3 = ["morning", "afternoon", "night"]
SLOTS_4 = ["morning", "afternoon", "evening", "night"]

_UNICODE_FRACTIONS = {"½": "0.5", "¼": "0.25", "¾": "0.75"}
_QTY = r"(?:\d{1,2}(?:[./]\d{1,2})?|\d?[½¼¾])"
_PATTERN = re.compile(rf"(?<![\w./]){_QTY}(?:\s*[-–—+]\s*{_QTY}){{2,3}}(?![\w./])")


def _qty(token: str) -> float | None:
    token = token.strip()
    for sym, rep in _UNICODE_FRACTIONS.items():
        if sym in token:
            whole = token.replace(sym, "")
            return (float(whole) if whole else 0.0) + float(rep)
    try:
        if "/" in token:
            a, b = token.split("/")
            return float(a) / float(b) if float(b) else None
        return float(token)
    except ValueError:
        return None


def _slots(qtys: list[float | None], names: list[str]) -> list[dict]:
    return [{"time": n, "qty": q} for n, q in zip(names, qtys) if q]


def parse_schedule(frequency: str | None, timing_note: str | None = None,
                   duration: str | None = None) -> dict:
    raw = clean_text(" ".join(x for x in (frequency, timing_note, duration) if x), 160)
    text = raw.lower()
    sched: dict = {"slots": [], "per_day": None, "prn": False, "timing": None,
                   "duration_days": None, "recognized": False, "interval_hours": None, "raw": raw}
    if not text:
        return sched

    # ---- timing relative to food ---------------------------------------
    if re.search(r"before\s+(?:food|meals?|breakfast|lunch|dinner)|\ba\.?c\.?\b|empty\s+stomach", text):
        sched["timing"] = "empty_stomach" if "empty" in text else "before_food"
    elif re.search(r"after\s+(?:food|meals?|breakfast|lunch|dinner)|\bp\.?c\.?\b", text):
        sched["timing"] = "after_food"
    elif re.search(r"with\s+(?:food|meals?)|during\s+meals?", text):
        sched["timing"] = "with_food"

    # ---- duration ---------------------------------------------------------
    m = re.search(r"\b(\d{1,3})\s*(days?|weeks?|wks?|months?)\b", text)
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        days = n * (7 if unit.startswith(("week", "wk")) else 30 if unit.startswith("month") else 1)
        sched["duration_days"] = min(days, 365) or None

    # ---- as needed ---------------------------------------------------------
    if re.search(r"\bsos\b|\bp\.?r\.?n\.?\b|as\s+needed|if\s+needed|when\s+(?:needed|required)|if\s+required", text):
        sched["prn"] = True
        sched["recognized"] = True

    # ---- numeric pattern: 1-0-1 / 1-1-1-1 / 1/2-0-1/2 ------------------------
    m = _PATTERN.search(text)
    if m:
        parts = [p for p in re.split(r"\s*[-–—+]\s*", m.group(0))]
        names = SLOTS_3 if len(parts) == 3 else SLOTS_4 if len(parts) == 4 else None
        if names:
            qtys = [_qty(p) for p in parts]
            # a slot holds at most 10 tablets: anything bigger is not a dose pattern (e.g. a date)
            if all(q is not None and q <= 10 for q in qtys):
                sched["slots"] = _slots(qtys, names)
                sched["per_day"] = float(sum(qtys))
                sched["recognized"] = True
                return sched

    # ---- words -------------------------------------------------------------
    qty = 1.0
    qm = re.search(r"(\d+(?:/\d+)?|[½¼¾])\s*(?:tab|tabs|tablet|tablets|cap|caps|capsule|capsules)\b", text)
    if qm:
        qty = _qty(qm.group(1)) or 1.0

    interval = re.search(r"\bq\.?\s*(\d{1,2})\s*h\b|every\s+(\d{1,2})\s*(?:h|hrs?|hours?)\b", text)
    night = re.search(r"\bh\.?s\.?\b|bed\s*time|at\s+night|\bnocte\b|night", text)
    if interval:
        hrs = int(interval.group(1) or interval.group(2))
        if 1 <= hrs <= 24:
            per = 24 // hrs
            sched["interval_hours"] = hrs
            sched["per_day"] = qty * per
            sched["recognized"] = True
            names = {2: ["morning", "night"], 3: SLOTS_3, 4: SLOTS_4}.get(per)
            if names and hrs in (12, 8, 6):
                sched["slots"] = [{"time": n, "qty": qty} for n in names]
            return sched
    if re.search(r"\bq\.?i\.?d\.?\b|four\s+times|4\s+times", text):
        names = SLOTS_4
    elif re.search(r"\bt\.?d\.?s\.?\b|\bt\.?i\.?d\.?\b|thrice|three\s+times|3\s+times", text):
        names = SLOTS_3
    elif re.search(r"\bb\.?d\.?\b|\bb\.?i\.?d\.?\b|twice|two\s+times|2\s+times", text):
        names = ["morning", "night"]
    elif night and not re.search(r"\bo\.?d\.?\b", text):
        names = ["night"]
        sched["timing"] = sched["timing"] or "bedtime"
    elif re.search(r"\bo\.?d\.?\b|\bq\.?d\.?\b|once\s*(?:a\s*)?(?:daily|day)|\bdaily\b|1\s*time", text):
        names = ["night"] if night else ["morning"]
    elif re.search(r"\bstat\b|single\s+dose|one\s+time", text):
        sched["per_day"] = qty
        sched["recognized"] = True
        return sched
    else:
        return sched  # leave unrecognised; the UI asks the user to confirm

    sched["slots"] = [{"time": n, "qty": qty} for n in names]
    sched["per_day"] = qty * len(names)
    sched["recognized"] = True
    return sched
