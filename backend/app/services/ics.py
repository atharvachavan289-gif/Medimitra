"""Builds an iCalendar (.ics) file of medicine reminders.

Medicine names come from an uploaded document (untrusted), so every text value
is cleaned and escaped per RFC 5545 — otherwise a crafted name containing a
line break could inject extra calendar properties.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from ..security import clean_text

SLOT_TIMES = {"morning": (8, 0), "afternoon": (14, 0), "evening": (18, 0), "night": (21, 0)}

# "Take" in each supported language, used in the reminder title.
TAKE_WORD = {
    "English": "Take", "Hindi": "दवा लें", "Marathi": "औषध घ्या", "Gujarati": "દવા લો",
    "Bengali": "ওষুধ খান", "Tamil": "மருந்து உட்கொள்ளவும்", "Telugu": "మందు వేసుకోండి",
    "Kannada": "ಔಷಧಿ ತೆಗೆದುಕೊಳ್ಳಿ", "Malayalam": "മരുന്ന് കഴിക്കുക", "Punjabi": "ਦਵਾਈ ਲਓ",
}

# "Test due" in each supported language, used in follow-up test reminders.
TEST_WORD = {
    "English": "Test due", "Hindi": "जाँच करवाएँ", "Marathi": "तपासणी करा", "Gujarati": "તપાસ કરાવો",
    "Bengali": "পরীক্ষা করান", "Tamil": "பரிசோதனை செய்யவும்", "Telugu": "పరీక్ష చేయించుకోండి",
    "Kannada": "ಪರೀಕ್ಷೆ ಮಾಡಿಸಿ", "Malayalam": "പരിശോധന നടത്തുക", "Punjabi": "ਜਾਂਚ ਕਰਵਾਓ",
}

NOTE = "Reminder created by MediMitra from your prescription. Always follow your doctor's instructions."


def escape_text(value: str) -> str:
    value = clean_text(value, 300)
    return (value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,"))


def fold(line: str) -> str:
    """Fold to 75 octets per line without splitting a UTF-8 character."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out, current, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        limit = 75 if not out else 74  # continuation lines start with a space
        if size + n > limit:
            out.append(current)
            current, size = "", 0
        current += ch
        size += n
    out.append(current)
    return "\r\n ".join(out)


def build_ics(medicines: list[dict], language: str, start: date,
              days_override: int | None = None, default_days: int = 7) -> tuple[str, int]:
    """Return (ics text, number of events). Each medicine repeats for its own
    prescribed duration; `days_override` (from the user) wins over everything."""
    take = TAKE_WORD.get(language, TAKE_WORD["English"])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MediMitra//Medicine reminders//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    events = 0
    for med in medicines:
        sched = med.get("schedule") or {}
        if sched.get("prn"):
            continue
        for slot in sched.get("slots", []):
            hm = SLOT_TIMES.get(slot.get("time"))
            if not hm:
                continue
            events += 1
            title = f"{take}: {med.get('name', '')} {med.get('strength') or ''}".strip()
            qty = slot.get("qty") or 1
            qty_txt = int(qty) if float(qty).is_integer() else qty
            count = days_override or sched.get("duration_days") or default_days
            count = max(1, min(int(count), 365))
            desc = f"{qty_txt} per dose. {NOTE}"
            if not days_override and not sched.get("duration_days"):
                desc += f" No duration was on the prescription, so {default_days} days were assumed; edit as needed."
            if sched.get("timing"):
                desc = f"{sched['timing'].replace('_', ' ')}. " + desc
            lines += [
                "BEGIN:VEVENT",
                f"UID:{uuid.uuid4()}@medimitra.local",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{start.strftime('%Y%m%d')}T{hm[0]:02d}{hm[1]:02d}00",  # floating = local time
                "DURATION:PT10M",
                f"RRULE:FREQ=DAILY;COUNT={count}",
                f"SUMMARY:{escape_text(title)}",
                f"DESCRIPTION:{escape_text(desc)}",
                "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{escape_text(title)}", "TRIGGER:PT0M", "END:VALARM",
                "END:VEVENT",
            ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n", events


def add_months(d: date, months: int) -> date:
    """Calendar-aware month arithmetic (31 Jan + 1 month = 28/29 Feb)."""
    index = d.month - 1 + months
    year, month = d.year + index // 12, index % 12 + 1
    last = [31, 29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28, 31, 30, 31, 30,
            31, 31, 30, 31, 30, 31][month - 1]
    return date(year, month, min(d.day, last))


def build_test_reminders_ics(reminders: list[dict], language: str, today: date) -> tuple[str, int]:
    """Recurring all-day "test due" events. The *interval is chosen by the person* (or their
    doctor); this function never decides how often a test is needed."""
    word = TEST_WORD.get(language, TEST_WORD["English"])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MediMitra//Test reminders//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    events = 0
    for r in reminders:
        months = max(1, min(int(r["every_months"]), 24))
        first = r.get("first_date") or add_months(today, months)
        count = max(2, min(12, 24 // months))
        title = f"{word}: {r['test']}"
        desc = (f"Repeats every {months} month(s). The interval was chosen by you; ask your doctor how often "
                f"this test is needed. {NOTE}")
        events += 1
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uuid.uuid4()}@medimitra.local",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{first.strftime('%Y%m%d')}",
            f"RRULE:FREQ=MONTHLY;INTERVAL={months};COUNT={count}",
            f"SUMMARY:{escape_text(title)}",
            f"DESCRIPTION:{escape_text(desc)}",
            # a week ahead (to book the test) and at 9am on the day
            "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{escape_text(title)}", "TRIGGER:-P7D", "END:VALARM",
            "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{escape_text(title)}", "TRIGGER:PT9H", "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n", events
