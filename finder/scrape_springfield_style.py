#!/usr/bin/env python3
"""Springfield, MO business-license scraper.

Searches https://www1.springfieldmo.gov/buslic/Default.aspx one date window at a
time (default: week by week), clicks through every results page, and writes
springfield_new_businesses.csv.

Usage:
  .venv/bin/python scrape_licenses.py                     # Jan 1 this year -> today
  .venv/bin/python scrape_licenses.py --start 11/01/2026 --end 12/09/2026
  .venv/bin/python scrape_licenses.py --days 14 --headed  # 2-week windows, show browser
"""
import argparse
import os
import asyncio
import csv
import random
import re
import sys
from datetime import date, datetime, timedelta

from playwright.async_api import async_playwright, TimeoutError as PWTimeout

URL = "https://www1.springfieldmo.gov/buslic/Default.aspx"
MAX_TRIES = 240  # ~8 hours of waiting per window if the server is down
CAP = 500  # site returns at most 500 rows for "All" categories
FIELDS = ["License_Number", "License_Category", "Business_Name", "Business_Address",
          "Owner_Name", "Owner_Address", "Phone_Number", "Year_Paid", "Status"]
LIC_RE = re.compile(r"\b[A-Z]{2,5}\d{0,4}-\d{3,8}\b")
PHONE_RE = re.compile(r"\(?\d{3}\)?\s*-?\s*\d{3}\s*-\s*\d{4}")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


async def pause():
    await asyncio.sleep(random.uniform(1.0, 2.0))


def fmt(d):
    return d.strftime("%m/%d/%Y")


def clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip(" ,")


# ---------------------------------------------------------------- page helpers
async def is_error_page(page, resp=None):
    if resp is not None and resp.status >= 400:
        return True
    html = await page.content()
    return "cf-error-details" in html or "cf-error-source" in html or "Server Error in" in html


async def postback(page, action):
    """Run an action that triggers an ASP.NET postback; return False on server error."""
    try:
        async with page.expect_navigation(timeout=120_000) as nav:
            await action()
        resp = await nav.value
    except PWTimeout:
        return False
    return not await is_error_page(page, resp)


async def run_search(page, start, end):
    """Fresh search for one date window. Retries if the city server errors."""
    for attempt in range(1, MAX_TRIES + 1):
        try:
            resp = await page.goto(URL, timeout=60_000)
            if not await is_error_page(page, resp):
                await page.select_option("#ddlBusinessCat", "All")
                await page.fill("#startdate", fmt(start))
                await page.fill("#enddate", fmt(end))
                if await postback(page, lambda: page.click("#btnSubmit")):
                    return True
        except Exception as e:  # network hiccup
            log(f"   ! {type(e).__name__}: {e}")
        wait = min(30 * attempt, 120)
        log(f"   ! server error on {fmt(start)}-{fmt(end)} (try {attempt}/{MAX_TRIES}), waiting {wait}s")
        await asyncio.sleep(wait)
    return False


# ---------------------------------------------------------------- table parsing
async def find_results_table(page):
    """The results grid = the table whose rows contain license numbers."""
    for t in await page.query_selector_all("table"):
        txt = await t.inner_text()
        if LIC_RE.search(txt) and not await t.query_selector("table"):
            return t
    # fallback: outermost table containing license numbers
    for t in await page.query_selector_all("table"):
        if LIC_RE.search(await t.inner_text()):
            return t
    return None


def split_owner(lines):
    """Owner block = name, address lines, phone. Pull the phone out separately."""
    lines = [clean(l) for l in lines if clean(l)]
    phone = ""
    rest = []
    for l in lines:
        m = PHONE_RE.search(l)
        if m and not phone:
            phone = re.sub(r"\s+", "", m.group(0))
            leftover = clean(l.replace(m.group(0), ""))
            leftover = re.sub(r"^(phone|ph|tel)\s*:?\s*", "", leftover, flags=re.I)
            if leftover:
                rest.append(leftover)
        else:
            rest.append(l)
    name = rest[0] if rest else ""
    addr = ", ".join(rest[1:])
    return name, addr, phone


def header_key(h):
    h = h.lower()
    if "license" in h:
        return "LicCat"        # "License No./Category": number, then category
    if "owner" in h:
        return "Owner"         # "Owner Name/Address": name, address lines, phone
    if "business" in h:
        return "BizNameAddr"   # "Business Name/Address": name, then address lines
    if "year" in h or "paid" in h:
        return "Year_Paid"
    if "status" in h:
        return "Status"
    return None


async def parse_table(table):
    rows = await table.query_selector_all(":scope > tbody > tr, :scope > tr")
    headers = []
    out = []
    for tr in rows:
        ths = await tr.query_selector_all(":scope > th")
        if ths:
            headers = [header_key(clean(await th.inner_text())) for th in ths]
            continue
        tds = await tr.query_selector_all(":scope > td")
        texts = [await td.inner_text() for td in tds]
        joined = " ".join(texts)
        if not LIC_RE.search(joined):
            continue  # pager row or spacer
        rec = {f: "" for f in FIELDS}
        if headers and len(headers) == len(texts):
            for key, txt in zip(headers, texts):
                lines = [clean(l) for l in txt.splitlines() if clean(l)]
                if key == "Owner":
                    rec["Owner_Name"], rec["Owner_Address"], rec["Phone_Number"] = split_owner(lines)
                elif key == "LicCat":
                    m = LIC_RE.search(" ".join(lines))
                    rec["License_Number"] = m.group(0) if m else (lines[0] if lines else "")
                    rec["License_Category"] = clean(" ".join(lines).replace(rec["License_Number"], "", 1))
                elif key == "BizNameAddr":
                    rec["Business_Name"] = lines[0] if lines else ""
                    rec["Business_Address"] = ", ".join(lines[1:])
                elif key:
                    rec[key] = ", ".join(lines)
        else:
            rec.update(parse_unlabelled(texts))
        if not rec["License_Number"]:
            m = LIC_RE.search(joined)
            rec["License_Number"] = m.group(0) if m else ""
        out.append(rec)
    return out


def parse_unlabelled(texts):
    """Fallback when there's no header row: guess by content."""
    rec = {}
    cells = [[clean(l) for l in t.splitlines() if clean(l)] for t in texts]
    for lines in cells:
        blob = " ".join(lines)
        if LIC_RE.fullmatch(blob):
            rec["License_Number"] = blob
        elif PHONE_RE.search(blob) and "Owner_Name" not in rec:
            rec["Owner_Name"], rec["Owner_Address"], rec["Phone_Number"] = split_owner(lines)
        elif re.fullmatch(r"(19|20)\d{2}", blob):
            rec["Year_Paid"] = blob
        elif blob.upper() in ("ACTIVE", "INACTIVE", "EXPIRED", "PENDING", "ISSUED", "CLOSED", "REVOKED"):
            rec["Status"] = blob
        elif "License_Category" not in rec and blob.isupper() and not re.search(r"\d", blob):
            rec["License_Category"] = blob
        elif "Business_Name" not in rec:
            rec["Business_Name"] = lines[0] if lines else ""
            if len(lines) > 1:
                rec["Business_Address"] = ", ".join(lines[1:])
        elif not rec.get("Business_Address"):
            rec["Business_Address"] = blob
    return rec


# ---------------------------------------------------------------- pagination
async def next_page_link(table, current):
    """Find the pager link for page current+1, or the '...' / 'Next' that leads past it."""
    links = await table.query_selector_all("a[href*='__doPostBack'], a[href*='Page$']")
    want = str(current + 1)
    dots, nxt = None, None
    for a in links:
        t = clean(await a.inner_text())
        href = await a.get_attribute("href") or ""
        if t == want or f"Page${want}'" in href:
            return a
        if t in ("...", "…"):
            dots = a  # keep the LAST '...' (the forward one)
        if t.lower() in ("next", ">", ">>", "next >"):
            nxt = a
    if nxt:
        return nxt
    if dots:
        href = await dots.get_attribute("href") or ""
        m = re.search(r"Page\$(\d+)", href)
        if m and int(m.group(1)) > current:
            return dots
    return None


async def scrape_window(page, start, end, redo=0):
    """All rows for one date window (every page). Returns list of dicts."""
    if not await run_search(page, start, end):
        log(f"   X gave up on {fmt(start)}-{fmt(end)} after retries")
        return None
    rows, pg_no = [], 1
    while True:
        table = await find_results_table(page)
        if table is None:
            break  # no results
        page_rows = await parse_table(table)
        rows.extend(page_rows)
        log(f"   page {pg_no}: {len(page_rows)} rows (window total {len(rows)})")
        link = await next_page_link(table, pg_no)
        if not link:
            break
        await pause()
        ok = await postback(page, link.click)
        if not ok:  # retry the same page click once via a fresh search is complex; retry click
            log("   ! page click failed, waiting 30s and retrying window")
            if redo >= 20:
                log("   X too many page failures, giving up on this window")
                return None
            await asyncio.sleep(30)
            return await scrape_window(page, start, end, redo + 1)
        pg_no += 1
    return rows


async def scrape_range(page, start, end, depth=0):
    """Scrape a window; if it hits the 500 cap, split it in half and redo."""
    log(f"{'  ' * depth}Searching {fmt(start)} -> {fmt(end)}")
    rows = await scrape_window(page, start, end)
    if rows is None:
        return [], [(start, end)]
    if len(rows) >= CAP and start < end:
        mid = start + (end - start) // 2
        log(f"{'  ' * depth}  hit {CAP}-row cap, splitting into smaller windows")
        a, fa = await scrape_range(page, start, mid, depth + 1)
        b, fb = await scrape_range(page, mid + timedelta(days=1), end, depth + 1)
        return a + b, fa + fb
    if len(rows) >= CAP:
        log(f"  WARNING: single day {fmt(start)} still returns {CAP}+ rows; some may be missing")
    return rows, []


# ---------------------------------------------------------------- main
def windows(start, end, days):
    cur = start
    while cur <= end:
        stop = min(cur + timedelta(days=days - 1), end)
        yield cur, stop
        cur = stop + timedelta(days=1)


async def main():
    ap = argparse.ArgumentParser()
    today = date.today()
    ap.add_argument("--start", default=f"01/01/{today.year}", help="MM/DD/YYYY")
    ap.add_argument("--end", default=fmt(today), help="MM/DD/YYYY")
    ap.add_argument("--days", type=int, default=7, help="days per search window")
    ap.add_argument("--out", default="new_businesses.csv")
    ap.add_argument("--headed", action="store_true", help="show the browser")
    args = ap.parse_args()
    start = datetime.strptime(args.start, "%m/%d/%Y").date()
    end = datetime.strptime(args.end, "%m/%d/%Y").date()

    seen, results, failed = set(), [], []
    # resume: keep rows already saved and skip windows already finished
    done_path = args.out + ".done"
    done = set(open(done_path).read().split()) if os.path.exists(done_path) else set()
    if done and os.path.exists(args.out):
        with open(args.out, newline="") as f:
            for r in csv.DictReader(f):
                key = (r["License_Number"], r["Owner_Name"])
                if key not in seen:
                    seen.add(key)
                    results.append(r)
        log(f"Resuming: {len(done)} windows already done, {len(results)} rows kept")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not args.headed)
        page = await browser.new_page(user_agent=UA)
        wins = list(windows(start, end, args.days))
        for i, (a, b) in enumerate(wins, 1):
            wkey = f"{fmt(a)}-{fmt(b)}"
            if wkey in done:
                continue
            log(f"=== Window {i}/{len(wins)} ===")
            rows, fails = await scrape_range(page, a, b)
            failed += fails
            new = 0
            for r in rows:
                key = (r["License_Number"], r["Owner_Name"])
                if key in seen:
                    continue
                seen.add(key)
                results.append(r)
                new += 1
            log(f"   +{new} new unique (total {len(results)})")
            write_csv(args.out, results)  # save as we go
            if not fails:
                with open(done_path, "a") as f:
                    f.write(wkey + "\n")
            await pause()
        await browser.close()

    write_csv(args.out, results)
    log(f"DONE: {len(results)} unique licenses -> {args.out}")
    if failed:
        log("These windows FAILED (server errors) - rerun them with --start/--end:")
        for a, b in failed:
            log(f"   {fmt(a)} - {fmt(b)}")
        sys.exit(2)


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    asyncio.run(main())
