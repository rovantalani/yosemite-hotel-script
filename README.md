# Yosemite Valley Lodge Availability Monitor

A Python script that polls the Yosemite Valley Lodge reservation site every N minutes and sends you an email the moment a room becomes available for your dates.

Uses [Playwright](https://playwright.dev/python/) to drive a real browser — necessary because the booking site relies on JavaScript-rendered content and jQuery datepickers.

---

## How it works

1. Opens the reservation search page in a Chromium browser
2. Selects Yosemite Valley Lodge from the property dropdown
3. Sets your check-in / check-out dates via the jQuery datepicker API
4. Clicks "Check Availability" and waits for results
5. Parses available room cards (with a full-page text fallback)
6. Sends a Gmail alert if any rooms are found
7. Sleeps for `CHECK_INTERVAL_MINUTES` and repeats

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### 2. Configure the script

Open `monitor.py` and edit the block at the top of the file:

```python
# Booking details
CHECKIN_DATE  = "08/02/2026"   # MM/DD/YYYY
CHECKOUT_DATE = "08/03/2026"   # MM/DD/YYYY
NUM_ADULTS    = 2
NUM_CHILDREN  = 0

# How often to check (minutes)
CHECK_INTERVAL_MINUTES = 30

# Gmail sender credentials
EMAIL_SENDER   = "you@gmail.com"
EMAIL_PASSWORD = "xxxx xxxx xxxx xxxx"   # Gmail App Password (see below)

# Who gets alerted
EMAIL_RECIPIENTS = [
    "you@gmail.com",
    "someone-else@example.com",
]
```

> **Security note:** `EMAIL_PASSWORD` is a [Gmail App Password](https://myaccount.google.com/apppasswords), not your main Gmail password. App passwords are 16 characters and can be revoked individually. Never commit real credentials — consider using environment variables or a `.env` file (not tracked by git) before sharing this repo.

### 3. Run

```bash
python monitor.py
```

Set `HEADLESS = True` in the config block to run the browser silently in the background (recommended for long-running sessions).

---

## Requirements

- Python 3.10+
- `playwright>=1.44.0`

---

## Tip: monitor multiple nights in parallel

Rooms at Yosemite Valley Lodge often open up one night at a time rather than as a full multi-night block. If you're flexible on exact dates or want to catch any opening across a range, run a **separate instance per night** — each with its own single-night window:

```
# Terminal 1 — night of Sep 1
CHECKIN_DATE = "09/01/2026"  CHECKOUT_DATE = "09/02/2026"

# Terminal 2 — night of Sep 2
CHECKIN_DATE = "09/02/2026"  CHECKOUT_DATE = "09/03/2026"

# Terminal 3 — night of Sep 3
CHECKIN_DATE = "09/03/2026"  CHECKOUT_DATE = "09/04/2026"
```

Each instance runs independently and will email you the moment its specific night opens up.

---

## Notes

- The script sends **one email per availability window** — it won't spam you if rooms stay available across multiple check cycles. Once rooms disappear and reappear, you'll get a fresh alert.
- Debug screenshots (`debug_before_click.png`, `debug_after_click.png`) and a page text dump are written locally each run — useful if the scraper stops working after a site update. These files are excluded from git via `.gitignore`.
- The reservation site URL (`reservations.ahlsmsworld.com/Yosemite`) is the backend used by `travelyosemite.com`. If it stops working, check whether the site has migrated to a new booking engine.
