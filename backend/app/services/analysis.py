"""Pipeline: validated rows in -> deterministic analysis out. No network, no AI."""
from __future__ import annotations

from typing import Any

from . import drugs, labs

REVIEW_NOTES = {"name_approximate", "name_unknown", "strength_inferred", "schedule_unclear",
                "hard_to_read", "unit_unrecognized", "not_in_catalog"}


def analyze_document(rows: dict[str, Any], profile: dict | None = None,
                     prior_purposes: dict[str, str] | None = None) -> dict:
    """`rows` = {"patient": {...}, "report_date": str|None, "medicines": [...], "tests": [...]}"""
    profile = profile or {}
    meds = drugs.build_medicine_items(rows.get("medicines", []), prior_purposes)
    warnings = drugs.check_safety(meds, profile)
    tests = labs.analyze_tests(rows.get("tests", []), profile, (rows.get("patient") or {}).get("sex"))
    review = sum(1 for m in meds if REVIEW_NOTES & set(m["notes"])) + \
        sum(1 for t in tests if REVIEW_NOTES & set(t["notes"]))
    return {
        "patient": rows.get("patient") or {},
        "report_date": rows.get("report_date"),
        "medicines": meds,
        "warnings": warnings,
        "tests": tests,
        "summary": {
            "medicines": len(meds),
            "warnings": len(warnings),
            "serious_warnings": sum(1 for w in warnings if w["severity"] in ("critical", "high")),
            "needs_review": review,
            # medicines that are not in the checked list: no interaction/duplicate/allergy/dose check ran for them
            "unchecked": [m["primary_name"] for m in meds if "name_unknown" in m["notes"]],
            "tests": labs.summarize(tests),
        },
    }
