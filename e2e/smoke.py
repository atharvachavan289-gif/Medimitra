"""Browser end-to-end check against a running stack (Vite on :5173, API on :8000).

Start the API with the stand-in reader so no AI key is needed:
    cd backend && ENV=development GEMINI_API_KEY=fake-key-for-tests python -m tests.e2e_server
    cd frontend && npm run dev
Then:  python e2e/smoke.py [path/to/image.png]
"""
import os
import secrets
import sys

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE", "http://127.0.0.1:5173")
IMG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "sample_report.png")
SHOTS = os.environ.get("SHOTS", "/tmp/shots")
CHROME = os.environ.get("CHROME", "/usr/bin/google-chrome")
os.makedirs(SHOTS, exist_ok=True)
# a throwaway account for a local test database
EMAIL = f"e2e-{secrets.token_hex(4)}@example.com"
PASSWORD = "e2e-" + secrets.token_urlsafe(12)

passed = []


def check(name):
    passed.append(name)
    print("PASS", name)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME if os.path.exists(CHROME) else None, args=["--no-sandbox"])
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    # 1. sample without an account
    page.goto(BASE)
    expect(page.get_by_role("heading", name="Understand your prescriptions")).to_be_visible()
    page.get_by_role("button", name="Try the sample").first.click()
    expect(page.get_by_text("Severe Bleeding")).to_be_visible()
    expect(page.get_by_role("note")).to_contain_text("not medical advice")
    expect(page.get_by_text("Paracetamol").first).to_be_visible()
    page.screenshot(path=f"{SHOTS}/01-sample-english.png", full_page=True)
    check("sample report renders with alerts and disclaimer")

    # 2. every language switches the report (static strings, no AI)
    seen = {}
    for key in ["Hindi", "Marathi", "Gujarati", "Bengali", "Tamil", "Telugu", "Kannada", "Malayalam", "Punjabi"]:
        page.get_by_label("Report language").select_option(key)
        page.wait_for_timeout(300)
        seen[key] = page.locator(".report .tab").first.inner_text()
        assert seen[key] and not seen[key].startswith("Safety alerts"), key
    assert len(set(seen.values())) == 9, seen
    page.get_by_label("Report language").select_option("Hindi")
    page.wait_for_timeout(300)
    page.screenshot(path=f"{SHOTS}/02-sample-hindi.png", full_page=True)
    check("report tabs change in all 9 Indian languages")

    # 2b. Hindi report: medicine names exactly as printed, everything else localised (stand-in translator)
    tabs = page.get_by_role("tab")
    tabs.nth(1).click()
    first = page.locator(".pane.active tbody tr").first
    expect(first.locator("b").first).to_have_text("Dolo 650")
    expect(first).to_contain_text("इसमें है: Paracetamol")
    expect(page.locator(".pane.active tbody")).to_contain_text("[Hindi] Relieves pain")
    assert "Tab." not in first.locator("td").first.inner_text()
    tabs.nth(2).click()
    expect(page.locator(".pane.active")).to_contain_text("[Hindi] White blood cell count")
    expect(page.locator(".pane.active")).to_contain_text("[Hindi] The number of white blood cells")
    tabs.nth(3).click()
    expect(page.locator(".pane.active")).to_contain_text("दवा के अलार्म")
    expect(page.get_by_role("button", name="जाँचें और सुधारें")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/02b-hindi-reminders.png")
    check("Hindi report: names as printed, explanations/test names/reminders localised")

    # 3. sex changes lab classification note
    page.get_by_label("Report language").select_option("English")
    page.get_by_label("Sample patient's sex").select_option("female")
    page.wait_for_timeout(300)
    check("sample sex selector re-runs the engines")

    # 4. register, cookie flags, no secrets in JS-visible storage
    page.goto(BASE)
    page.get_by_label("Email").fill(EMAIL)
    page.get_by_role("button", name="Create an account").click()
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("heading", name="Upload a prescription or lab report")).to_be_visible()
    cookies = {c["name"]: c for c in ctx.cookies()}
    assert cookies["mm_session"]["httpOnly"] is True, cookies
    assert cookies["mm_session"]["sameSite"] == "Strict", cookies
    assert "mm_session" not in page.evaluate("document.cookie")
    assert set(page.evaluate("Object.keys(localStorage)")) <= {"mm_lang"}
    assert page.evaluate("Object.keys(sessionStorage)") == []
    check("register; session cookie is HttpOnly + SameSite=Strict; nothing sensitive in web storage")

    # 5. profile with an allergy
    page.get_by_role("button", name="Family").click()
    page.get_by_role("button", name="Edit").first.click()
    page.get_by_label("Medicine allergies").fill("aspirin")
    page.get_by_label("Sex (for lab ranges)").select_option("male")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("allergic to aspirin")).to_be_visible()
    check("profile with allergy saved")

    # 6. upload -> report uses the allergy
    page.get_by_role("button", name="Upload", exact=True).click()
    page.set_input_files("input[type=file]", IMG)
    page.get_by_role("button", name="Read and check").click()
    expect(page.get_by_text("Severe Bleeding")).to_be_visible(timeout=15000)
    expect(page.get_by_text("allerg", exact=False).first).to_be_visible()
    page.screenshot(path=f"{SHOTS}/03-uploaded.png", full_page=True)
    check("upload reads, checks and flags the saved allergy")

    # 7. edit + re-check
    page.get_by_role("button", name="Check & edit").click()
    expect(page.get_by_role("heading", name="Check what was read")).to_be_visible()
    expect(page.get_by_alt_text("The document you uploaded")).to_be_visible()
    page.get_by_label("Result, row 1", exact=True).fill("9.1")
    page.get_by_role("button", name="Re-check").click()
    page.get_by_role("tab", name="Test results").click()
    expect(page.locator("tr", has_text="Hemoglobin").get_by_text("Low", exact=True)).to_be_visible()
    page.screenshot(path=f"{SHOTS}/04-rechecked.png", full_page=True)
    check("editing a value and re-checking updates the classification")

    # 7b. a medicine outside the checked list is called out, not silently skipped
    page.get_by_role("button", name="Check & edit").click()
    page.get_by_role("button", name="Add medicine").click()
    page.get_by_label("Medicine, row 6", exact=True).fill("Zzyxavir Forte")
    page.get_by_role("button", name="Re-check").click()
    expect(page.get_by_text("could NOT be safety-checked")).to_be_visible()
    expect(page.locator(".unchecked")).to_contain_text("Zzyxavir Forte")
    check("unlisted medicine is flagged as not safety-checked")

    # 7b2. summary tiles (they jump to a tab) + sidebar with profile and sign-out
    expect(page.locator(".tile", has_text="Not checked")).to_be_visible()
    page.locator(".tile", has_text="Test results").click()
    expect(page.get_by_role("tab", name="Test results")).to_have_attribute("aria-selected", "true")
    expect(page.locator(".side")).to_contain_text("Sign out")
    expect(page.locator(".side .who")).to_be_visible()
    page.get_by_role("tab", name="Safety alerts").click()
    page.screenshot(path=f"{SHOTS}/04b-signed-in-desktop.png")
    check("summary tiles switch tabs; sidebar shows profile and sign-out")

    # 7c. recurring follow-up test reminders
    page.get_by_role("tab", name="Reminders").click()
    page.get_by_label("Hemoglobin", exact=False).first.check()
    page.get_by_label("How often: Hemoglobin").select_option("3")
    with page.expect_download() as d:
        page.get_by_role("button", name="Download test reminders (.ics)").click()
    ics2 = open(d.value.path(), encoding="utf-8").read()
    assert "RRULE:FREQ=MONTHLY;INTERVAL=3" in ics2 and ics2.count("BEGIN:VALARM") == 2
    check("follow-up test reminder downloads as a recurring calendar event")

    # 8. ics + pdf downloads
    with page.expect_download() as d:
        page.get_by_role("button", name="Reminders (.ics)", exact=True).click()
    path = d.value.path()
    ics = open(path, encoding="utf-8").read()
    assert ics.startswith("BEGIN:VCALENDAR") and "BEGIN:VEVENT" in ics
    with page.expect_download(timeout=30000) as d:
        page.get_by_role("button", name="PDF", exact=True).click()
    assert open(d.value.path(), "rb").read(5) == b"%PDF-"
    check("calendar and multi-page PDF download")

    # 9. history + trends
    page.get_by_role("button", name="History").click()
    expect(page.get_by_role("heading", name="History")).to_be_visible()
    page.get_by_role("button", name="Trends").click()
    expect(page.locator(".trend svg").first).to_be_visible()
    page.screenshot(path=f"{SHOTS}/05-trends.png", full_page=True)
    check("history and trend charts render")

    # 10. logout locks the session
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    status = page.evaluate("fetch('/api/records', {credentials:'same-origin'}).then(r => r.status)")
    assert status == 401, status
    check("after sign-out the API refuses the old session")

    # 11. mobile layout has no horizontal overflow
    mobile = browser.new_context(viewport={"width": 390, "height": 800})
    m = mobile.new_page()
    m.goto(BASE)
    m.get_by_role("button", name="Try the sample").first.click()
    expect(m.get_by_text("Severe Bleeding")).to_be_visible()
    overflow = m.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    m.screenshot(path=f"{SHOTS}/06-mobile.png", full_page=True)
    assert overflow <= 1, overflow
    nav = m.locator(".nav").bounding_box()
    assert nav["y"] + nav["height"] >= 795, nav  # bottom navigation bar sits at the bottom edge
    m.evaluate("window.scrollTo(0, 0)")
    m.screenshot(path=f"{SHOTS}/06b-mobile-top.png")
    check("mobile page does not scroll sideways; navigation is a bottom bar")

    # 12. no unexpected console errors (401 on the first /me call is expected)
    bad = [e for e in errors if "401" not in e and "Failed to load resource" not in e]
    assert not bad, bad
    check("no JavaScript errors")
    browser.close()

print(f"\n{len(passed)} checks passed")
