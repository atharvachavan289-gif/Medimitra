"""Deterministic medicine analysis: name resolution, interaction rules,
duplicate therapy, daily-dose limits and allergy checks.

The AI only *reads* the prescription. Everything that decides whether a
combination is risky is plain, testable code driven by `data/drugs_data.py`.
"""
from __future__ import annotations

import difflib
import re
from datetime import date

from ..data.drugs_data import (ALLERGY_GROUPS, BRANDS, DRUGS, DUPLICATE_CLASSES, FORM_WORDS,
                               GENERIC_ALIASES, RULES)
from ..security import clean_text
from .schedule import parse_schedule

SEVERITY_ORDER = {"critical": 0, "high": 1, "moderate": 2, "low": 3}

_KNOWN_NAMES = sorted(set(BRANDS) | set(DRUGS) | set(GENERIC_ALIASES))


_LEADING_FORMS = {"tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "capsules",
                  "syp", "sy", "syr", "syrup", "susp", "suspension", "inj", "injection", "oint", "ointment",
                  "drops"}


def primary_name(written: str) -> str:
    """The name the patient knows: exactly what is printed on the prescription, minus a leading
    "Tab." / "Cap." marker ("Tab. Dolo 650" -> "Dolo 650"). Never the generic name."""
    words = re.sub(r"^\s*([A-Za-z]+)[\-\u2013:](?=\s|[A-Za-z])", r"\1 ", written).split()   # "Tab- Amlodac", "Tab-Cloff"
    while len(words) > 1 and words[0].lower().strip(".,-:") in _LEADING_FORMS:
        words.pop(0)
    return " ".join(words)


def join_purposes(parts: list[tuple[str, str]]) -> str:
    """"Ibuprofen: Relieves pain.; ..." would look broken, so the full stop is dropped between parts."""
    last = len(parts) - 1
    return "; ".join(f"{name}: {text if i == last else text.rstrip('.। ')}" for i, (name, text) in enumerate(parts))


def label(item: dict) -> str:
    """"Ecosprin 75 (Aspirin)": the written name first, the ingredient in brackets."""
    main, generic = item["primary_name"], item["display_name"]
    if not item["generics"] or main.lower() == generic.lower():
        return main
    return f"{main} ({generic})"


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.lower())


def _resolve_generic(part: str) -> str | None:
    part = part.strip().lower()
    part = GENERIC_ALIASES.get(part, part)
    return part if part in DRUGS else None


def resolve_medicine(raw: str) -> dict:
    """Map a name as written ("Tab. Dolo 650") to generic ingredient(s)."""
    text = clean_text(raw, 80).lower()
    inside = re.findall(r"\(([^)]*)\)", text)                  # "Dolo 650 (Paracetamol)"
    text = re.sub(r"\([^)]*\)", " ", text)
    number = None
    words: list[str] = []
    for tok in _tokens(text):
        if tok[0].isdigit():
            number = number or tok
        elif tok not in FORM_WORDS:
            words.append(tok)
    name = " ".join(words)
    result = {"generics": [], "brand": None, "match": "none", "strength_guess": number}
    if not name:
        return result

    # 1) combination written with generics: "amoxicillin + clavulanic acid"
    parts = [p for p in re.split(r"\s*(?:\+|/|&|\band\b)\s*", re.sub(r"[^a-z+/& ]", " ", text)) if p.strip()]
    clean_parts = [" ".join(w for w in p.split() if w not in FORM_WORDS) for p in parts]
    gens = [_resolve_generic(p) for p in clean_parts if p]
    if gens and all(gens):
        result.update(generics=list(dict.fromkeys(gens)), match="exact")
        return result

    # 2) exact brand or generic, then longest word-prefix ("pan d 40" -> "pan d")
    for n in range(len(words), 0, -1):
        candidate = " ".join(words[:n])
        if candidate in BRANDS:
            result.update(generics=list(BRANDS[candidate]), brand=candidate.title(), match="exact")
            return result
        g = _resolve_generic(candidate)
        if g:
            result.update(generics=[g], match="exact")
            return result

    # 3) a generic named in brackets after an unknown brand
    for chunk in inside:
        g = _resolve_generic(chunk)
        if g:
            result.update(generics=[g], match="exact", brand=name.title())
            return result

    # 4) approximate match for OCR / handwriting slips; always flagged for review
    if len(name) >= 5:
        for cand in difflib.get_close_matches(name, _KNOWN_NAMES, n=1, cutoff=0.86):
            if cand[0] != name[0]:
                continue
            if cand in BRANDS:
                result.update(generics=list(BRANDS[cand]), brand=cand.title(), match="fuzzy")
            else:
                g = _resolve_generic(cand)
                if g:
                    result.update(generics=[g], match="fuzzy")
            if result["generics"]:
                return result
    return result


_STRENGTH = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mg|mcg|µg|ug|g|iu|ml|%)?", re.I)


def parse_strength_mg(strength: str | None) -> float | None:
    if not strength:
        return None
    m = _STRENGTH.search(strength.replace(",", ""))
    if not m:
        return None
    value, unit = float(m.group(1)), (m.group(2) or "mg").lower()
    if unit == "mg":
        return value
    if unit == "g":
        return value * 1000
    if unit in {"mcg", "µg", "ug"}:
        return value / 1000
    return None  # IU, ml, % — not comparable to a mg limit


def _age(profile: dict) -> int | None:
    year = profile.get("birth_year")
    return date.today().year - year if isinstance(year, int) else None


def build_medicine_items(rows: list[dict], prior_purposes: dict[str, str] | None = None) -> list[dict]:
    prior_purposes = prior_purposes or {}
    items: list[dict] = []
    for idx, row in enumerate(rows, start=1):
        written = clean_text(row.get("name"), 80)
        if not written:
            continue
        res = resolve_medicine(written)
        strength = clean_text(row.get("strength"), 40) or None
        inferred = False
        if not strength and res["strength_guess"] and res["generics"]:
            strength, inferred = f"{res['strength_guess']} mg", True
        sched = parse_schedule(row.get("frequency"), row.get("timing_note"), row.get("duration"))

        generics = res["generics"]
        if generics:
            display = " + ".join(g.title() for g in generics)
            purposes = [(g, DRUGS[g]["purpose"]) for g in generics]
            purpose = (purposes[0][1] if len(purposes) == 1
                       else join_purposes([(g.title(), p) for g, p in purposes]))
            parts = [{"name": g.title(), "text_en": p} for g, p in purposes]
            source = "catalog"
        else:
            display = written
            purpose = clean_text(row.get("purpose_en") or prior_purposes.get(written.lower()), 200) or None
            parts = []
            source = "ai" if purpose else "none"

        notes: list[str] = []
        if res["match"] == "fuzzy":
            notes.append("name_approximate")
        if not generics:
            notes.append("name_unknown")
        if inferred:
            notes.append("strength_inferred")
        if not sched["recognized"]:
            notes.append("schedule_unclear")
        if row.get("legibility") == "uncertain":
            notes.append("hard_to_read")
        items.append({
            "id": f"m{idx}", "name_as_written": written, "primary_name": primary_name(written),
            "display_name": display, "brand": res["brand"],
            "generics": generics, "match": res["match"], "strength": strength, "strength_inferred": inferred,
            "schedule": sched, "frequency_raw": clean_text(row.get("frequency"), 40) or None,
            "duration_raw": clean_text(row.get("duration"), 40) or None,
            "purpose_en": purpose, "purpose_parts": parts, "purpose_source": source, "notes": notes,
        })
    return items


def _warning(kind: str, severity: str, rule_id: str, drugs: list[str], title: str, desc: str, rec: str) -> dict:
    return {"kind": kind, "severity": severity, "rule_id": rule_id, "drugs": drugs,
            "title_en": title, "description_en": desc, "recommendation_en": rec}


def check_safety(items: list[dict], profile: dict | None = None) -> list[dict]:
    profile = profile or {}
    warnings: list[dict] = []

    # ---- interactions between different medicines (one warning per rule) ---------
    by_rule: dict[str, dict] = {}
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            for rule in RULES:
                hit = any(
                    (ga != gb) and ((ga in rule["a"] and gb in rule["b"]) or (ga in rule["b"] and gb in rule["a"]))
                    for ga in a["generics"] for gb in b["generics"]
                )
                if not hit:
                    continue
                w = by_rule.setdefault(rule["id"], _warning(
                    "interaction", rule["severity"], rule["id"], [],
                    rule["title"], rule["description"], rule["recommendation"]))
                for name in (label(a), label(b)):
                    if name not in w["drugs"]:
                        w["drugs"].append(name)
    warnings.extend(by_rule.values())

    # ---- duplicate therapy: same ingredient, or two medicines of one class ---------
    by_ingredient: dict[str, list[str]] = {}
    by_class: dict[str, dict[str, set[str]]] = {}
    for it in items:
        for g in it["generics"]:
            names = by_ingredient.setdefault(g, [])
            if it["primary_name"] not in names:
                names.append(it["primary_name"])
            cls = DRUGS.get(g, {}).get("cls")
            if cls in DUPLICATE_CLASSES:
                by_class.setdefault(cls, {}).setdefault(g, set()).add(label(it))
    for g, names in by_ingredient.items():
        if len(names) > 1:
            extra = (" Taking more than 4 g of paracetamol a day can seriously damage the liver."
                     if g == "paracetamol" else "")
            warnings.append(_warning(
                "duplicate", "high" if g == "paracetamol" else "moderate", f"duplicate-{g}", names,
                "Same Ingredient Twice",
                f"{' and '.join(names)} {'both' if len(names) == 2 else 'all'} contain {g.title()}, so you could take a double dose without realising.{extra}",
                "Ask your doctor or pharmacist whether you need both; do not take them together unless told to."))
    for cls, members in by_class.items():
        if len(members) > 1:
            gens = sorted(members)
            warnings.append(_warning(
                "duplicate", "moderate", f"class-{cls}", [n for g in gens for n in sorted(members[g])],
                "Two Medicines of the Same Type",
                f"{' and '.join(g.title() for g in gens)} belong to the same group of medicines and are rarely taken together.",
                "Check with the prescriber that both are intended."))

    # ---- daily dose limit (adults only; one active ingredient) ------------------
    age = _age(profile)
    if age is None or age >= 18:
        per_generic: dict[str, tuple[float, list[str]]] = {}
        for it in items:
            if len(it["generics"]) != 1 or it["schedule"].get("prn"):
                continue
            mg = parse_strength_mg(it["strength"])
            per_day = it["schedule"].get("per_day")
            if mg and per_day:
                g = it["generics"][0]
                total, names = per_generic.get(g, (0.0, []))
                per_generic[g] = (total + mg * per_day, names + [label(it)])
        for g, (total, names) in per_generic.items():
            limit = DRUGS.get(g, {}).get("max_mg")
            if limit and total > limit:
                warnings.append(_warning(
                    "max_dose", "high", f"maxdose-{g}", list(dict.fromkeys(names)), "Daily Dose Looks Too High",
                    f"The written schedule adds up to about {total:g} mg of {g.title()} a day. The usual adult maximum on standard labelling is {limit:g} mg a day.",
                    "Check the strength and how often it is taken with your doctor or pharmacist before taking it."))

    # ---- allergies from the person's profile -----------------------------------
    for allergy in profile.get("allergies", []) or []:
        key = clean_text(allergy, 40).lower()
        covered = ALLERGY_GROUPS.get(key) or ({key} if key in DRUGS else set())
        if not covered:
            continue
        for it in items:
            hit = [g for g in it["generics"] if g in covered]
            if hit:
                warnings.append(_warning(
                    "allergy", "high", f"allergy-{key}", [label(it)], "Possible Allergy",
                    f"The profile lists an allergy to {clean_text(allergy, 40)}. {it['primary_name']} contains {hit[0].title()}, which is in that group.",
                    "Do not take it until you have checked with your doctor or pharmacist."))

    warnings.sort(key=lambda w: (SEVERITY_ORDER[w["severity"]], w["rule_id"]))
    for n, w in enumerate(warnings, start=1):
        w["id"] = f"w{n}"
    return warnings
