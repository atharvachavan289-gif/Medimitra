"""Unit tests for the deterministic engines (no network, no database)."""
from datetime import date

import pytest

from app.data.drugs_data import BRANDS, DRUGS, RULES
from app.data.labs_data import CATALOG
from app.services import drugs, labs
from app.services.analysis import analyze_document
from app.services.ics import add_months, build_ics, build_test_reminders_ics, escape_text, fold
from app.services.schedule import parse_schedule


# ------------------------------------------------------------------ schedule
@pytest.mark.parametrize("text,times,per_day", [
    ("1-0-1", ["morning", "night"], 2),
    ("1-1-1", ["morning", "afternoon", "night"], 3),
    ("0-0-1", ["night"], 1),
    ("1-1-1-1", ["morning", "afternoon", "evening", "night"], 4),
    ("1/2-0-1/2", ["morning", "night"], 1.0),
    ("½-0-½", ["morning", "night"], 1.0),
    ("1+0+1", ["morning", "night"], 2),
    ("BD", ["morning", "night"], 2),
    ("TDS", ["morning", "afternoon", "night"], 3),
    ("QID", ["morning", "afternoon", "evening", "night"], 4),
    ("OD", ["morning"], 1),
    ("once daily", ["morning"], 1),
    ("HS", ["night"], 1),
    ("OD at night", ["night"], 1),
    ("2 tab BD", ["morning", "night"], 4),
    ("every 8 hours", ["morning", "afternoon", "night"], 3),
])
def test_schedule_patterns(text, times, per_day):
    s = parse_schedule(text)
    assert [x["time"] for x in s["slots"]] == times
    assert s["per_day"] == per_day
    assert s["recognized"]


def test_schedule_timing_and_duration():
    s = parse_schedule("1-0-1", "after food", "5 days")
    assert s["timing"] == "after_food" and s["duration_days"] == 5
    assert parse_schedule("BD before meals x 2 weeks")["duration_days"] == 14
    assert parse_schedule("OD", "empty stomach")["timing"] == "empty_stomach"
    assert parse_schedule("TDS with food")["timing"] == "with_food"
    assert parse_schedule("OD", None, "1 month")["duration_days"] == 30


def test_schedule_prn_and_unknown():
    s = parse_schedule("SOS")
    assert s["prn"] and s["recognized"] and not s["slots"]
    s = parse_schedule("as needed for pain")
    assert s["prn"]
    u = parse_schedule("whenever you remember maybe")
    assert not u["recognized"] and u["slots"] == []
    assert not parse_schedule(None)["recognized"]


def test_schedule_never_reads_dates_or_strength_as_a_pattern():
    assert not parse_schedule("2026-08-27")["recognized"]
    assert not parse_schedule("500mg")["recognized"]


# -------------------------------------------------------------------- drugs
@pytest.mark.parametrize("raw,generics,match", [
    ("Dolo 650", ["paracetamol"], "exact"),
    ("Tab. Crocin", ["paracetamol"], "exact"),
    ("Combiflam", ["ibuprofen", "paracetamol"], "exact"),
    ("Augmentin 625", ["amoxicillin", "clavulanic acid"], "exact"),
    ("Pan D 40", ["pantoprazole", "domperidone"], "exact"),
    ("Taxim-O", ["cefixime"], "exact"),
    ("Paracetamol 500mg", ["paracetamol"], "exact"),
    ("Amoxicillin + Clavulanic acid", ["amoxicillin", "clavulanic acid"], "exact"),
    ("Unknownbrand (Metformin)", ["metformin"], "exact"),
    ("Acetaminophen", ["paracetamol"], "exact"),
    ("Parcetamol", ["paracetamol"], "fuzzy"),
    ("Atorvastatn", ["atorvastatin"], "fuzzy"),
])
def test_resolve_medicine(raw, generics, match):
    r = drugs.resolve_medicine(raw)
    assert r["generics"] == generics and r["match"] == match


def test_unknown_medicine_is_not_guessed():
    for raw in ("Xyzzyplex 10", "Zorbitol", "ab"):
        r = drugs.resolve_medicine(raw)
        assert r["generics"] == [] and r["match"] == "none"


def test_every_brand_and_rule_points_at_known_generics():
    for brand, gens in BRANDS.items():
        assert all(g in DRUGS for g in gens), brand
    names = set(DRUGS)
    for rule in RULES:
        assert rule["a"] <= names | {"potassium chloride"} and rule["b"] <= names, rule["id"]
        assert rule["severity"] in {"critical", "high", "moderate", "low"}


def _items(*rows):
    return drugs.build_medicine_items([{"name": n, "strength": s, "frequency": f} for n, s, f in rows])


def test_critical_interaction_found_with_brand_names():
    w = drugs.check_safety(_items(("Ecosprin 75", "75 mg", "0-0-1"), ("Warf 5", "5 mg", "0-0-1")))
    assert w[0]["severity"] == "critical" and w[0]["rule_id"] == "aspirin-warfarin"


def test_class_rules_fire_for_every_member():
    for nsaid in ("ibuprofen", "diclofenac", "naproxen"):
        w = drugs.check_safety(_items((nsaid, None, "BD"), ("warfarin", None, "OD")))
        assert any(x["rule_id"] == "warfarin-nsaid" for x in w), nsaid
    for pde5 in ("sildenafil", "tadalafil"):
        w = drugs.check_safety(_items((pde5, None, "OD"), ("Nitrocontin", None, "BD")))
        assert w and w[0]["severity"] == "critical"


def test_no_false_alarm_for_safe_pair_or_single_drug():
    assert drugs.check_safety(_items(("Amlodipine", "5 mg", "OD"), ("Metformin", "500 mg", "BD"))) == []
    assert drugs.check_safety(_items(("Paracetamol", "500 mg", "TDS"))) == []


def test_duplicate_ingredient_across_brands():
    w = drugs.check_safety(_items(("Dolo 650", None, "TDS"), ("Crocin", "500 mg", "BD"), ("Combiflam", None, "BD")))
    dup = [x for x in w if x["kind"] == "duplicate"]
    assert len(dup) == 1 and dup[0]["severity"] == "high" and len(dup[0]["drugs"]) == 3


def test_class_duplicate_and_none_for_same_item():
    w = drugs.check_safety(_items(("Atorvastatin", None, "OD"), ("Rosuvastatin", None, "OD")))
    assert any(x["rule_id"] == "class-statin" for x in w)
    # a combination product must not warn against itself
    assert drugs.check_safety(_items(("Combiflam", None, "BD"))) == []


def test_max_daily_dose():
    w = drugs.check_safety(_items(("Paracetamol", "1000 mg", "QID"), ))
    assert not any(x["kind"] == "max_dose" for x in w)  # exactly 4000 mg is the limit
    w = drugs.check_safety(_items(("Paracetamol", "650 mg", "1-1-1-1"), ("Paracetamol", "500 mg", "TDS")))
    assert any(x["kind"] == "max_dose" for x in w)
    # as-needed doses cannot be added up; children are skipped (weight-based dosing)
    assert not drugs.check_safety(_items(("Paracetamol", "1000 mg", "SOS")))
    w = drugs.check_safety(_items(("Paracetamol", "1000 mg", "1-1-1-1"), ("Paracetamol", "500 mg", "TDS")),
                           {"birth_year": date.today().year - 6})
    assert not any(x["kind"] == "max_dose" for x in w)


def test_strength_units():
    assert drugs.parse_strength_mg("500 mg") == 500
    assert drugs.parse_strength_mg("0.5 g") == 500
    assert drugs.parse_strength_mg("250 mcg") == 0.25
    assert drugs.parse_strength_mg("10 ml") is None
    assert drugs.parse_strength_mg(None) is None


def test_allergy_from_profile():
    items = _items(("Augmentin", None, "BD"), ("Paracetamol", None, "TDS"))
    w = drugs.check_safety(items, {"allergies": ["Penicillin"]})
    allergy = [x for x in w if x["kind"] == "allergy"]
    assert len(allergy) == 1 and "Amoxicillin" in allergy[0]["description_en"]
    assert not [x for x in drugs.check_safety(items, {"allergies": ["pollen"]}) if x["kind"] == "allergy"]


# --------------------------------------------------------------------- labs
def _lab(name, value, unit=None, ref=None, profile=None, sex=None):
    return labs.analyze_tests([{"name": name, "value": value, "unit": unit, "reference_range": ref}],
                              profile or {}, sex)[0]


def test_catalog_is_internally_consistent():
    ids = set()
    for t in CATALOG:
        assert t["id"] not in ids
        ids.add(t["id"])
        ranges = t["ref"].values() if isinstance(t["ref"], dict) else [t["ref"]]
        for lo, hi in ranges:
            assert lo is None or hi is None or lo < hi, t["id"]
        for key, (factor, _off) in t["conv"].items():
            assert factor > 0, (t["id"], key)
        assert t["measures"] and t["low"] and t["high"]


def test_every_alias_resolves_to_its_own_test():
    for t in CATALOG:
        for alias in t["aliases"]:
            found, how = labs.match_test(alias)
            assert found and found["id"] == t["id"] and how == "exact", (t["id"], alias)


def test_ranges_by_sex():
    assert _lab("Hemoglobin", "12.5", "g/dL", sex="male")["status"] == "low"
    assert _lab("Hemoglobin", "12.5", "g/dL", sex="female")["status"] == "normal"
    r = _lab("Hemoglobin", "12.5", "g/dL")  # sex unknown -> wider range, and says so
    assert r["status"] == "normal" and "sex_not_set_wider_range" in r["notes"]
    assert _lab("Hemoglobin", "12.5", "g/dL", profile={"sex": "male"})["status"] == "low"


def test_report_range_wins_over_builtin():
    r = _lab("Hemoglobin", "12.5", "g/dL", ref="12.0 - 15.5", sex="male")
    assert r["status"] == "normal" and r["range"]["source"] == "report"


def test_boundaries_are_inclusive():
    assert _lab("Hemoglobin", "13.0", "g/dL", sex="male")["status"] == "normal"
    assert _lab("Hemoglobin", "17.0", "g/dL", sex="male")["status"] == "normal"
    assert _lab("Hemoglobin", "17.1", "g/dL", sex="male")["status"] == "high"
    assert _lab("Hemoglobin", "12.9", "g/dL", sex="male")["status"] == "low"


@pytest.mark.parametrize("name,value,unit,canon", [
    ("Fasting Blood Sugar", "5.5", "mmol/L", 99.1),
    ("Total Cholesterol", "5.2", "mmol/L", 201.1),
    ("Creatinine", "88", "umol/L", 0.99),
    ("Hemoglobin", "135", "g/L", 13.5),
    ("Platelet Count", "2.5", "lakhs/cumm", 250.0),
    ("Platelet Count", "250000", None, 250.0),
    ("WBC", "7,200", "/cumm", 7.2),
    ("WBC", "7.2", "10^3/uL", 7.2),
    ("RBC", "4.8", "million/cumm", 4.8),
    ("Vitamin D", "75", "nmol/L", 30.0),
    ("HbA1c", "42", "mmol/mol", 6.0),
    ("TSH", "2.5", "uIU/mL", 2.5),
])
def test_unit_conversion(name, value, unit, canon):
    r = _lab(name, value, unit)
    assert r["canonical_value"] == pytest.approx(canon, abs=0.06)


def test_unknown_unit_never_guesses():
    r = _lab("Hemoglobin", "14", "furlongs")
    assert r["status"] == "unclassified" and "unit_unrecognized" in r["notes"]
    # but a range printed on the report can still be used safely in the report's own unit
    r = _lab("Hemoglobin", "14", "furlongs", ref="13 - 17")
    assert r["status"] == "normal"


def test_children_get_no_adult_ranges():
    r = _lab("Hemoglobin", "10", "g/dL", profile={"birth_year": date.today().year - 5, "sex": "male"})
    assert r["status"] == "unclassified" and "child_ranges_not_supported" in r["notes"]


def test_urgent_values_flagged():
    assert _lab("Potassium", "7.0", "mmol/L")["urgent"]
    assert _lab("Hemoglobin", "6.2", "g/dL", sex="female")["urgent"]
    assert not _lab("Potassium", "5.3", "mmol/L")["urgent"]
    assert _lab("Platelets", "15", "10^3/uL")["urgent"]


def test_qualifiers_and_non_numeric():
    r = _lab("CRP", "<0.5", "mg/L")
    assert r["qualifier"] == "<" and r["status"] == "normal"
    assert _lab("CRP", "<200", "mg/L")["status"] == "unclassified"
    assert _lab("HDL", ">80", "mg/dL", sex="male")["status"] == "normal"
    assert _lab("Hemoglobin", "Positive")["status"] == "non_numeric"


def test_unknown_test_with_report_range_is_still_classified():
    r = _lab("Lipoprotein (a)", "60", "mg/dL", ref="< 30")
    assert r["test_id"] is None and r["status"] == "high" and "not_in_catalog" in r["notes"]


def test_range_parsing():
    assert labs.parse_range("13.0 - 17.0") == (13.0, 17.0)
    assert labs.parse_range("4,000 - 11,000") == (4000.0, 11000.0)
    assert labs.parse_range("0.4 to 4.5") == (0.4, 4.5)
    assert labs.parse_range("< 100") == (None, 100.0)
    assert labs.parse_range("up to 5") == (None, 5.0)
    assert labs.parse_range("> 40") == (40.0, None)
    assert labs.parse_range("17 - 13") is None
    assert labs.parse_range("n/a") is None and labs.parse_range(None) is None


def test_fuzzy_match_flagged_and_short_names_exact_only():
    r = _lab("Hemoglobine", "14", "g/dL")
    assert r["test_id"] == "hemoglobin" and r["match"] == "fuzzy" and "name_approximate" in r["notes"]
    assert labs.match_test("Kx")[0] is None        # a short unknown name must not fuzzy-match "k"
    assert labs.match_test("Ph")[0] is None


# --------------------------------------------------------------------- full
def test_prescription_and_lab_in_one_document():
    a = analyze_document({"patient": {"sex": "male"}, "report_date": None,
                          "medicines": [{"name": "Dolo 650", "frequency": "TDS"}],
                          "tests": [{"name": "Hb", "value": "9.0", "unit": "g/dL"}]})
    assert a["summary"]["medicines"] == 1 and a["summary"]["tests"]["low"] == 1


def test_junk_rows_do_not_crash():
    a = analyze_document({"medicines": [{"name": ""}, {"name": "💊💊"}, {"name": "x" * 500, "frequency": "9" * 80}],
                          "tests": [{"name": "", "value": "1"}, {"name": "???", "value": "∞"}]})
    assert isinstance(a["medicines"], list)


# ---------------------------------------------------------------------- ics
def test_ics_structure_and_per_medicine_duration():
    items = drugs.build_medicine_items([
        {"name": "Dolo 650", "frequency": "1-0-1", "duration": "5 days"},
        {"name": "Warf 5", "strength": "5 mg", "frequency": "0-0-1"},
        {"name": "Crocin", "frequency": "SOS"},
    ])
    meds = [{"name": i["name_as_written"], "strength": i["strength"], "schedule": i["schedule"]} for i in items]
    text, events = build_ics(meds, "Hindi", date(2026, 12, 22))
    assert events == 3  # 2 for Dolo (morning, night) + 1 Warf; SOS excluded
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert text.count("BEGIN:VEVENT") == 3 and "RRULE:FREQ=DAILY;COUNT=5" in text
    assert "RRULE:FREQ=DAILY;COUNT=7" in text and "DTSTART:20261222T080000" in text
    assert "दवा लें" in text.replace("\r\n ", "")
    text2, _ = build_ics(meds, "English", date(2026, 12, 22), days_override=10)
    assert text2.count("COUNT=10") == 3


def test_ics_cannot_be_injected_through_medicine_names():
    evil = "Dolo\r\nBEGIN:VEVENT\r\nSUMMARY:pwned\r\nATTENDEE:mailto:x@evil.test;"
    meds = [{"name": evil, "strength": None, "schedule": {"slots": [{"time": "morning", "qty": 1}]}}]
    text, events = build_ics(meds, "English", date(2026, 1, 1))
    lines = text.replace("\r\n ", "").split("\r\n")          # unfold, then look at real property lines
    assert events == 1 and lines.count("BEGIN:VEVENT") == 1
    assert not any(l.startswith(("ATTENDEE", "ORGANIZER")) for l in lines)
    assert sum(l.startswith("SUMMARY:") for l in lines) == 1      # the payload stayed inside one escaped value
    assert escape_text("a,b;c\\d") == "a\\,b\\;c\\\\d"


def test_ics_lines_are_folded_without_breaking_characters():
    long = "औषध" * 60
    folded = fold("SUMMARY:" + long)
    for line in folded.split("\r\n"):
        assert len(line.encode()) <= 75
    assert folded.replace("\r\n ", "") == "SUMMARY:" + long


# ------------------------------------------------- unchecked medicines + test reminders
def test_unlisted_medicine_is_reported_as_unchecked_and_listed_ones_are_not():
    rows = {"medicines": [{"name": "Dolo 650", "frequency": "1-0-1"},
                          {"name": "Zzyxavir Forte", "frequency": "1-0-0"}], "tests": []}
    a = analyze_document(rows, {})
    assert a["summary"]["unchecked"] == ["Zzyxavir Forte"]
    assert analyze_document({"medicines": [{"name": "Dolo 650"}], "tests": []}, {})["summary"]["unchecked"] == []


def test_add_months_is_calendar_aware():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)
    assert add_months(date(2026, 12, 21), 12) == date(2027, 12, 21)


def test_test_reminders_ics_is_recurring_all_day_with_two_alarms():
    text, n = build_test_reminders_ics([{"test": "HbA1c", "every_months": 3, "first_date": None}], "Hindi", date(2026, 12, 21))
    assert n == 1
    assert "DTSTART;VALUE=DATE:20270321" in text
    assert "RRULE:FREQ=MONTHLY;INTERVAL=3;COUNT=8" in text
    assert text.count("BEGIN:VALARM") == 2 and "TRIGGER:-P7D" in text and "TRIGGER:PT9H" in text
    unfolded = text.replace("\r\n ", "")
    assert "जाँच करवाएँ: HbA1c" in unfolded


def test_test_reminders_cannot_be_injected_and_intervals_are_clamped():
    evil = "A\r\nATTENDEE:mailto:x@evil.test"
    text, _ = build_test_reminders_ics([{"test": evil, "every_months": 99, "first_date": date(2027, 1, 1)}], "English", date(2026, 1, 1))
    assert not any(line.startswith("ATTENDEE") for line in text.replace("\r\n ", "").split("\r\n"))
    assert "INTERVAL=24" in text


# ------------------------------------------------ names: the patient's own words come first
@pytest.mark.parametrize("written,expected", [
    ("Tab. Dolo 650", "Dolo 650"), ("Cap Omez", "Omez"), ("Syp. Ascoril LS", "Ascoril LS"),
    ("Combiflam", "Combiflam"), ("Tab Plus", "Plus"), ("Tablet", "Tablet"),
    ("Sy. Bethadoxin SF 12", "Bethadoxin SF 12"), ("Tab- Amlodac", "Amlodac"), ("Tab-Cloff", "Cloff"), ("Syr Zyrtec", "Zyrtec"), ("Inj. Neurobion", "Neurobion"),
])
def test_primary_name_is_what_was_printed(written, expected):
    assert drugs.primary_name(written) == expected


def test_medicine_items_lead_with_the_written_name_and_alerts_pair_it_with_the_ingredient():
    items = drugs.build_medicine_items([
        {"name": "Tab. Ecosprin 75", "frequency": "OD"}, {"name": "Warf 5", "frequency": "OD"},
    ])
    assert [i["primary_name"] for i in items] == ["Ecosprin 75", "Warf 5"]
    assert items[0]["display_name"] == "Aspirin"          # still available as the "contains" line
    w = drugs.check_safety(items)[0]
    assert w["drugs"] == ["Ecosprin 75 (Aspirin)", "Warf 5 (Warfarin)"]


def test_duplicate_and_allergy_text_use_written_names():
    items = drugs.build_medicine_items([
        {"name": "Tab. Dolo 650", "frequency": "TDS"}, {"name": "Combiflam", "frequency": "BD"}])
    dup = next(x for x in drugs.check_safety(items) if x["kind"] == "duplicate")
    assert dup["drugs"] == ["Dolo 650", "Combiflam"]
    assert "Dolo 650 and Combiflam both contain Paracetamol" in dup["description_en"]
    al = next(x for x in drugs.check_safety(items, {"allergies": ["paracetamol"]}) if x["kind"] == "allergy")
    assert al["description_en"].startswith("The profile lists an allergy to paracetamol. Dolo 650 contains Paracetamol")


def test_unlisted_medicine_keeps_its_written_name_and_has_no_purpose_parts():
    it = drugs.build_medicine_items([{"name": "Tab. Zzyxavir Forte", "frequency": "OD"}])[0]
    assert it["primary_name"] == "Zzyxavir Forte" and it["purpose_parts"] == [] and "name_unknown" in it["notes"]


def test_combination_purpose_is_split_per_ingredient():
    it = drugs.build_medicine_items([{"name": "Combiflam", "frequency": "BD"}])[0]
    assert [p["name"] for p in it["purpose_parts"]] == ["Ibuprofen", "Paracetamol"]
    assert it["purpose_en"].startswith("Ibuprofen: ") and ".;" not in it["purpose_en"]
