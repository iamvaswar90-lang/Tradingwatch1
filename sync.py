"""
Single-run TradingWatch Momentum Radar -> Google Sheets sync (for GitHub Actions).
Reads Google service account JSON from GOOGLE_SERVICE_ACCOUNT_JSON env var.
"""

import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

import gspread
from playwright.sync_api import sync_playwright

SHEET_ID = os.getenv("SHEET_ID", "1LEcN38SnRkzWV8tNzm1p3n2_O7fTkmVKzuwHiAG8h1Q")
TAB_NAME = os.getenv("TAB_NAME", "Silent Movers")
URL = "https://www.tradingwatch.in/momentum"
IST = ZoneInfo("Asia/Kolkata")


def scrape_stocks():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(URL, wait_until="networkidle", timeout=60_000)

        # Turn on "No volume spike only" filter
       page.wait_for_load_state("networkidle")

try:
    filter_btn = page.get_by_text("No volume spike only", exact=False).first
    filter_btn.wait_for(state="visible", timeout=15000)
    filter_btn.scroll_into_view_if_needed()
    filter_btn.click()
except Exception:
    page.screenshot(path="debug.png", full_page=True)
    raise
        page.wait_for_timeout(1500)

        rows = []
        for i, tr in enumerate(page.locator("table tbody tr").all(), start=1):
            cells = [td.inner_text().strip() for td in tr.locator("td").all()]
            if len(cells) >= 8:
                data = cells[1:9] if cells[0].isdigit() else cells[:8]
                symbol, direction, sector, from_open, listed_at, steadiness, vol, day_pct = data
                dir_label = "Bullish" if ("▲" in direction or from_open.startswith("+")) else "Bearish"
                rows.append([i, symbol, dir_label, sector, from_open, listed_at, steadiness, vol, day_pct, URL])

        browser.close()
        return rows


def update_sheet(rows):
    creds_dict = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
    gc = gspread.service_account_from_dict(creds_dict)
    ws = gc.open_by_key(SHEET_ID).worksheet(TAB_NAME)
    ws.batch_clear(["B9:K500"])

    now = dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    last_row = 8 + len(rows)

    ws.update(range_name="D3", values=[[f"Last Updated: {now}"]])
    ws.update(range_name=f"B9:K{last_row}", values=rows, value_input_option="USER_ENTERED")
    ws.update(range_name="B6", values=[[f"=COUNTA(C9:C{last_row})"]], value_input_option="USER_ENTERED")
    ws.update(range_name="E6", values=[[f'=COUNTIF(D9:D{last_row},"Bullish")']], value_input_option="USER_ENTERED")
    ws.update(range_name="H6", values=[[f'=COUNTIF(D9:D{last_row},"Bearish")']], value_input_option="USER_ENTERED")
    print(f"[{now}] Updated {len(rows)} stocks.")


if __name__ == "__main__":
    stocks = scrape_stocks()
    if not stocks:
        raise SystemExit("No rows found — skipped sheet overwrite.")
    update_sheet(stocks)
