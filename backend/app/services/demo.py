"""Built-in sample so anyone can try the real analysis engines with no API key,
no upload and no account. The *reading* step is replaced by this fixed sample;
the drug-safety, lab-range, schedule and translation code that follows is the
same code that runs on real uploads."""
from __future__ import annotations

SAMPLE_ROWS = {
    "patient": {"name": "Sample Patient", "age": "34", "sex": None},
    "report_date": None,
    "medicines": [
        {"name": "Tab. Dolo 650", "strength": None, "frequency": "1-1-1", "duration": "5 days",
         "timing_note": "after food", "purpose_en": None, "legibility": "clear"},
        {"name": "Combiflam", "strength": None, "frequency": "1-0-1", "duration": "3 days",
         "timing_note": "after food", "purpose_en": None, "legibility": "clear"},
        {"name": "Ecosprin 75", "strength": "75 mg", "frequency": "0-0-1", "duration": "30 days",
         "timing_note": "after food", "purpose_en": None, "legibility": "clear"},
        {"name": "Warf 5", "strength": "5 mg", "frequency": "0-0-1", "duration": "30 days",
         "timing_note": None, "purpose_en": None, "legibility": "clear"},
        {"name": "Pantocid 40", "strength": "40 mg", "frequency": "OD", "duration": "14 days",
         "timing_note": "before food", "purpose_en": None, "legibility": "uncertain"},
    ],
    "tests": [
        {"name": "Hemoglobin", "value": "14.2", "unit": "g/dL", "reference_range": "13.0 - 17.0"},
        {"name": "Total Leukocyte Count", "value": "11,800", "unit": "/uL", "reference_range": "4,000 - 11,000"},
        {"name": "Fasting Blood Sugar", "value": "108", "unit": "mg/dL", "reference_range": "70 - 99"},
        {"name": "Platelet Count", "value": "2.1", "unit": "lakhs/cumm", "reference_range": None},
        {"name": "Total Cholesterol", "value": "232", "unit": "mg/dL", "reference_range": None},
        {"name": "HDL Cholesterol", "value": "38", "unit": "mg/dL", "reference_range": None},
        {"name": "Triglycerides", "value": "1.9", "unit": "mmol/L", "reference_range": None},
        {"name": "SGPT (ALT)", "value": "38", "unit": "U/L", "reference_range": None},
        {"name": "Serum Creatinine", "value": "0.9", "unit": "mg/dL", "reference_range": None},
        {"name": "Vitamin D (25-OH)", "value": "14", "unit": "ng/mL", "reference_range": None},
        {"name": "TSH", "value": "6.2", "unit": "uIU/mL", "reference_range": None},
    ],
}
