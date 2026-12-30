"""Opens the deployed Streamlit app in a headless browser so it wakes up and runs its daily Nifty 500 auto-load."""
import os
import time

from playwright.sync_api import sync_playwright

URL = os.environ["APP_URL"]
HOLD = int(os.environ.get("HOLD_SECONDS", "900"))        # keep the session open while the data loads

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(URL, timeout=120_000)
    try:                                                   # app was hibernating
        page.get_by_role("button", name="Yes, get this app back up!").click(timeout=20_000)
        print("woke the app")
    except Exception:
        print("app already awake")
    time.sleep(HOLD)
    browser.close()
