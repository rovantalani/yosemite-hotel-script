"""
Yosemite Valley Lodge Availability Monitor
==========================================
Uses a real browser (Playwright) to check for room availability every
CHECK_INTERVAL_MINUTES and sends an email the moment a room is found.
All personal settings are at the top of this file.
"""

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION — edit these before running
# ─────────────────────────────────────────────────────────────────────────────

# Booking details
CHECKIN_DATE  = "09/02/2026"   # MM/DD/YYYY
CHECKOUT_DATE = "09/03/2026"   # MM/DD/YYYY
NUM_ADULTS    = 2
NUM_CHILDREN  = 0

# How often to check (minutes)
CHECK_INTERVAL_MINUTES = 30

# Email — sender (must be a Gmail address if using Gmail SMTP)
# IMPORTANT: replace with your own credentials before pushing to a public repo.
# Use a Gmail App Password (not your main password).
# Generate one at: myaccount.google.com/apppasswords
EMAIL_SENDER   = "person_1@gmail.com"
EMAIL_PASSWORD = "YOUR CREATED APP PASSWORD"     # Gmail App Password — revoke & replace before sharing

# Email — recipients (add or remove addresses from the list)
EMAIL_RECIPIENTS = [
    "person_1@gmail.com",
    "person_2@yahoo.fr",
]

# SMTP settings (defaults work for Gmail)
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587

# False = browser window is visible (good for debugging)
# True  = browser runs silently in the background (normal running mode)
HEADLESS = False

# Log file path
LOG_FILE = "yosemite_monitor.log"

# ─────────────────────────────────────────────────────────────────────────────
# END OF CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────

import re
import time
import smtplib
import logging
import traceback
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ── URLs ──────────────────────────────────────────────────────────────────────

LODGE_PAGE        = "https://www.travelyosemite.com/lodging/yosemite-valley-lodge/"
RESERVATIONS_BASE = "https://reservations.ahlsmsworld.com/Yosemite"

# ── Email ─────────────────────────────────────────────────────────────────────

def send_email(rooms: list[dict]) -> None:
    subject = f"[Yosemite Alert] Room available {CHECKIN_DATE} – {CHECKOUT_DATE}!"
    lines = [
        "Good news! The following room(s) are available at Yosemite Valley Lodge",
        f"for {CHECKIN_DATE} → {CHECKOUT_DATE} ({NUM_ADULTS} adult(s)):",
        "",
    ]
    for i, room in enumerate(rooms, 1):
        lines.append(f"  {i}. {room.get('name', 'Unknown room type')}")
        if room.get("price"):
            lines.append(f"     Price: {room['price']}")
        if room.get("link"):
            lines.append(f"     Book: {room['link']}")
        lines.append("")
    lines += ["Act fast — availability can disappear quickly!", "", f"Direct booking page: {LODGE_PAGE}"]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = EMAIL_SENDER
    msg["To"]      = ", ".join(EMAIL_RECIPIENTS)
    msg.attach(MIMEText("\n".join(lines), "plain"))
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.sendmail(EMAIL_SENDER, EMAIL_RECIPIENTS, msg.as_string())
        log.info("Email sent to %s", ", ".join(EMAIL_RECIPIENTS))
    except Exception as exc:
        log.error("Failed to send email: %s", exc)


# ── Availability check ────────────────────────────────────────────────────────

def check_availability() -> list[dict]:
    m, d, y = CHECKIN_DATE.split("/")
    arrival = f"{m}/{d}/{y[2:]}"       # "08/30/2026" → "08/30/26"
    m, d, y = CHECKOUT_DATE.split("/")
    departure = f"{m}/{d}/{y[2:]}"

    search_url = (
        f"{RESERVATIONS_BASE}/Search/Accomodations"
        f"?ArrivalDate={arrival}&DepartureDate={departure}"
        f"&Adults={NUM_ADULTS}&Children={NUM_CHILDREN}&UnitCount=1&MultiPropCode=Y"
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=HEADLESS)
        page = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
        ).new_page()

        try:
            # ── 1. Load the search page ────────────────────────────────────────
            log.info("Loading page…")
            page.goto(search_url, wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_selector("#box-widget_ProductSelection", timeout=20_000)
            page.wait_for_timeout(2_000)

            # ── 2. Select Yosemite Valley Lodge ────────────────────────────────
            log.info("Selecting property…")
            selected = page.evaluate("""() => {
                const sel = document.querySelector('#box-widget_ProductSelection');
                if (!sel) return 'not found';
                const opts = Array.from(sel.options);
                const target = opts.find(o => o.text.toLowerCase().includes('valley'))
                             || opts.find(o => o.value !== '');
                if (!target) return 'no option';
                sel.value = target.value;
                sel.dispatchEvent(new Event('change', { bubbles: true }));
                return 'selected: ' + target.text;
            }""")
            log.info("Property: %s", selected)
            page.wait_for_timeout(2_000)

            # ── 3. Set dates via jQuery datepicker ─────────────────────────────
            # Build JS Date(year, month-1, day) args from MM/DD/YYYY
            am, ad, ay = CHECKIN_DATE.split("/")
            dm, dd, dy = CHECKOUT_DATE.split("/")
            arr_js  = f"new Date({ay}, {int(am)-1}, {int(ad)})"   # e.g. new Date(2026, 7, 30)
            dep_js  = f"new Date({dy}, {int(dm)-1}, {int(dd)})"

            log.info("Setting dates…")
            page.evaluate(f"""() => {{
                const arr = document.querySelector('input[name="ArrivalDate"]')
                         || document.querySelector('input.wxa-input-date-picker');
                if (arr) {{
                    if (window.$ && $(arr).data('datepicker')) {{
                        $(arr).datepicker('setDate', {arr_js});
                    }} else {{
                        arr.removeAttribute('disabled');
                        arr.value = '{arrival}';
                        arr.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    }}
                }}
                const all = document.querySelectorAll('input[name="DepartureDate"], input.wxa-input-date-picker');
                const dep = all.length > 1 ? all[1] : all[0];
                if (dep) {{
                    if (window.$ && $(dep).data('datepicker')) {{
                        $(dep).datepicker('setDate', {dep_js});
                    }} else {{
                        dep.removeAttribute('disabled');
                        dep.value = '{departure}';
                        dep.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    }}
                }}
            }}""")
            page.wait_for_timeout(500)

            # Close any open datepicker calendar popup before clicking the button
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)

            # ── 4. Screenshot before click ─────────────────────────────────────
            page.screenshot(path="debug_before_click.png")
            log.info("Screenshot: debug_before_click.png")

            # ── 5. Click the visible Check Availability button by bounding box ──
            # There are two buttons on the page with the same name. We loop through
            # all matches, find the one that is actually visible (has a non-zero
            # bounding box), remove its disabled state, then click at its exact
            # screen coordinates via Playwright's CDP mouse — giving event.isTrusted=true.
            log.info("Finding visible Check Availability button…")
            all_btns = page.locator(
                'input[name="wxa-form-button-submit"], input.wxa-form-button, button.wxa-form-button'
            ).all()
            log.info("Buttons found: %d", len(all_btns))

            clicked = False
            for btn in all_btns:
                box = btn.bounding_box()
                if box and box["width"] > 0 and box["height"] > 0:
                    log.info("Visible button at x=%.0f y=%.0f — clicking", box["x"], box["y"])
                    btn.evaluate("el => el.removeAttribute('disabled')")
                    page.mouse.click(
                        box["x"] + box["width"] / 2,
                        box["y"] + box["height"] / 2,
                    )
                    clicked = True
                    break

            if not clicked:
                log.warning("No visible button found — page may not have loaded correctly")

            # ── 6. Wait for results ────────────────────────────────────────────
            log.info("Waiting for results…")
            try:
                page.wait_for_url("**/Search/**", timeout=20_000)
            except PlaywrightTimeout:
                pass
            page.wait_for_timeout(5_000)

            log.info("Final URL: %s", page.url)
            page.screenshot(path="debug_after_click.png")
            log.info("Screenshot: debug_after_click.png")

            try:
                with open("debug_page_text.txt", "w", encoding="utf-8") as f:
                    f.write(f"URL: {page.url}\n\n{page.inner_text('body')}")
                log.info("Page text saved: debug_page_text.txt")
            except Exception:
                pass

            return _parse_rooms(page)

        finally:
            browser.close()


# ── Result parsing ────────────────────────────────────────────────────────────

def _parse_rooms(page) -> list[dict]:
    rooms = []

    card_selectors = [
        ".wxa-unit", ".unit-type", ".room-type", ".rate-row", ".room-card",
        "[class*='unit-card']", "[class*='room-type']", "[class*='rate-plan']",
        ".product-item", "li.available", ".wxa-product",
    ]
    cards = []
    for sel in card_selectors:
        try:
            els = page.locator(sel).all()
            if els:
                cards = els
                log.debug("Parsed %d card(s) via '%s'", len(els), sel)
                break
        except Exception:
            pass

    for card in cards:
        try:
            name = _first_text(card, [
                "h2", "h3", "h4", ".unit-name", ".room-name",
                "[class*='name']", "[class*='title']",
            ])
            price = _first_text(card, [
                ".price", ".rate", "[class*='price']", "[class*='rate']", "[class*='cost']",
            ])
            if not price:
                m = re.search(r"\$[\d,]+(?:\.\d{2})?", card.inner_text())
                price = m.group() if m else ""
            try:
                anchor = card.locator("a[href]").first
                href = anchor.get_attribute("href") if anchor.count() else ""
                link = href if (href and href.startswith("http")) else (
                    RESERVATIONS_BASE + href if href else LODGE_PAGE
                )
            except Exception:
                link = LODGE_PAGE
            if name:
                rooms.append({"name": name, "price": price, "link": link})
        except Exception:
            pass

    if rooms:
        return rooms

    # ── Fallback: full-page text scan ─────────────────────────────────────────
    try:
        full_text = page.inner_text("body").lower()
    except Exception:
        return []

    no_avail_phrases = [
        "no rooms available", "no availability", "no results",
        "sold out", "not available", "no units available",
        "0 results", "no accommodations",
    ]
    if any(p in full_text for p in no_avail_phrases):
        log.debug("Page says no availability.")
        return []

    prices = re.findall(r"\$[\d,]+(?:\.\d{2})?", full_text)
    if prices:
        log.warning("Found prices but couldn't parse room cards — sending generic alert.")
        return [{"name": "Room(s) may be available — check the site",
                 "price": f"Detected: {', '.join(dict.fromkeys(prices[:5]))}",
                 "link": LODGE_PAGE}]

    return []


def _first_text(locator, selectors: list[str]) -> str:
    for sel in selectors:
        try:
            el = locator.locator(sel).first
            if el.count():
                t = el.inner_text().strip()
                if t:
                    return t
        except Exception:
            pass
    return ""


# ── Main loop ─────────────────────────────────────────────────────────────────

def main() -> None:
    log.info("=" * 60)
    log.info("Yosemite Valley Lodge monitor started")
    log.info("  Check-in  : %s", CHECKIN_DATE)
    log.info("  Check-out : %s", CHECKOUT_DATE)
    log.info("  Guests    : %d adult(s), %d child(ren)", NUM_ADULTS, NUM_CHILDREN)
    log.info("  Interval  : every %d minutes", CHECK_INTERVAL_MINUTES)
    log.info("  Notifying : %s", ", ".join(EMAIL_RECIPIENTS))
    log.info("  Headless  : %s", HEADLESS)
    log.info("=" * 60)

    interval = CHECK_INTERVAL_MINUTES * 60
    notified = False

    while True:
        try:
            log.info("Checking availability…")
            rooms = check_availability()

            if rooms:
                log.info("AVAILABLE — %d room type(s) found:", len(rooms))
                for r in rooms:
                    log.info("  • %s  %s", r["name"], r["price"])
                if not notified:
                    send_email(rooms)
                    notified = True
                else:
                    log.info("(email already sent this cycle; skipping duplicate)")
            else:
                log.info("No rooms available. Next check in %d min.", CHECK_INTERVAL_MINUTES)
                notified = False

        except PlaywrightTimeout:
            log.warning("Browser timed out (will retry next cycle)")
        except Exception:
            log.error("Unexpected error (will retry):\n%s", traceback.format_exc())

        time.sleep(interval)


if __name__ == "__main__":
    main()
