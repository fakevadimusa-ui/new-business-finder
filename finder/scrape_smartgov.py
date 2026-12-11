"""Any city on a SmartGov portal (example: Ozark MO) -> new_businesses.csv

Find your city: Google  "<your city> smartgovcommunity"  -> copy the address, pass it as --base.

1) Advanced search: Licensing / Business Registration, walk every results page.
2) For each record dated this year (list date), open its detail page for
   business name + submitted/issued dates.
Usage: .venv/bin/python -u finder/scrape_smartgov.py --base https://ci-ozark-mo.smartgovcommunity.com [--since 01/01/2026]
"""
import argparse, asyncio, csv, random, re, sys
from datetime import datetime
from playwright.async_api import async_playwright

BASE = "https://ci-ozark-mo.smartgovcommunity.com"
SEARCH = BASE + "/ApplicationPublic/ApplicationSearch"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
FIELDS = ["License_Number", "Business_Name", "Status", "Status_Date", "Submitted",
          "Issued", "Expires", "Address", "City", "Contact_Name", "Detail_URL"]


def log(m):
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def d(s):
    try:
        return datetime.strptime(s.strip(), "%m/%d/%Y").date()
    except Exception:
        return None


async def open_search(pg):
    await pg.goto(SEARCH, wait_until="networkidle", timeout=90000)
    await pg.click("text=Advanced Search")
    await pg.wait_for_selector("#Module", state="visible")
    await pg.select_option("#Module", "Licensing")
    await pg.wait_for_timeout(1000)
    await pg.select_option("[id='CaseType.Description']", "Business Registration")
    await pg.click("#Search")
    await pg.wait_for_selector(".search-result-item", timeout=90000)


LIST_JS = r"""() => Array.from(document.querySelectorAll('.search-result-item')).map(it => {
  const a = it.querySelector('.search-result-title a');
  const m = (a.getAttribute('onclick')||'').match(/Detail\/([0-9a-f-]+)/);
  const lines = it.innerText.split('\n').map(s=>s.trim()).filter(Boolean);
  return {num: a.innerText.trim(), guid: m ? m[1] : '', lines};
})"""


async def read_list(pg, since):
    items, page_no = [], 1
    total = await pg.inner_text(".search-results .float-end")
    log(f"Ozark search: {total}")
    while True:
        rows = await pg.evaluate(LIST_JS)
        first = rows[0]["num"] if rows else None
        old = 0
        for r in rows:
            L = r["lines"]  # num, type, "Status, date", street, city, contact
            st, _, sd = (L[2] if len(L) > 2 else "").partition(",")
            items.append({"License_Number": r["num"], "guid": r["guid"],
                          "Status": st.strip(), "Status_Date": sd.strip(),
                          "Address": L[3] if len(L) > 3 else "",
                          "City": L[4] if len(L) > 4 else "",
                          "Contact_Name": L[5] if len(L) > 5 else ""})
            dt = d(sd)
            if dt and dt < since:
                old += 1
        log(f"  page {page_no}: {len(rows)} rows ({old} older than {since:%m/%d/%Y})")
        if not rows:
            # a whole page older than the cutoff: list is newest-first, stop
            # (keep going 2 more pages to be safe against slight disorder)
            if getattr(read_list, "_grace", 0) >= 2:
                break
            read_list._grace = getattr(read_list, "_grace", 0) + 1
        page_no += 1
        await pg.wait_for_timeout(random.randint(1000, 2000))
        try:
            await pg.evaluate(f"ApplicationSearchAdvancedResults.gotoPage({page_no})")
            await pg.wait_for_function(
                "f => { const a=document.querySelector('.search-result-item .search-result-title a'); return a && a.innerText.trim() !== f; }",
                arg=first, timeout=60000)
        except Exception as e:
            log(f"  no page {page_no} ({str(e)[:80]}) - end of list")
            break
    return items


async def read_detail(pg, guid):
    url = f"{BASE}/LicensingPublic/LicenseLandingPagePublic/Index/{guid}"
    for attempt in range(3):
        try:
            await pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            await pg.wait_for_selector("#BusinessName", state="attached", timeout=30000)
            info = await pg.evaluate(r"""() => {
              const out = {name: (document.querySelector('#BusinessName')||{}).value || ''};
              document.querySelectorAll('td.project-section-field-label').forEach(td => {
                const k = td.innerText.trim(); const v = td.nextElementSibling;
                if (v && ['Submitted','Issued','Expires'].includes(k)) out[k] = v.innerText.trim();
              });
              return out;}""")
            return url, info
        except Exception as e:
            log(f"    detail retry {attempt + 1}: {str(e)[:80]}")
            await asyncio.sleep(10)
    return url, {}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=f"01/01/{datetime.now().year}")
    ap.add_argument("--out", default="new_businesses.csv")
    ap.add_argument("--base", default=BASE, help="your city's SmartGov address")
    args = ap.parse_args()
    global BASE, SEARCH
    BASE = args.base.rstrip("/")
    SEARCH = BASE + "/ApplicationPublic/ApplicationSearch"
    since = d(args.since)
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        pg = await b.new_page(user_agent=UA)
        await open_search(pg)
        items = await read_list(pg, since)
        seen, keep = set(), []
        for it in items:
            if it["License_Number"] in seen:
                continue
            seen.add(it["License_Number"])
            dt = d(it["Status_Date"])
            if dt and dt >= since:
                keep.append(it)
        log(f"{len(items)} listed, {len(keep)} dated since {since:%m/%d/%Y} -> opening detail pages")
        out = []
        for i, it in enumerate(keep, 1):
            url, info = await read_detail(pg, it["guid"])
            row = {k: it.get(k, "") for k in FIELDS}
            row.update(Business_Name=info.get("name", ""), Submitted=info.get("Submitted", ""),
                       Issued=info.get("Issued", ""), Expires=info.get("Expires", ""), Detail_URL=url)
            out.append(row)
            log(f"  {i}/{len(keep)} {row['License_Number']} {row['Business_Name']!r} submitted {row['Submitted']}")
            if i % 10 == 0:
                write(args.out, out)
            await asyncio.sleep(random.uniform(1, 2))
        write(args.out, out)
        await b.close()
    log(f"DONE: {len(out)} rows -> {args.out}")


def write(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    asyncio.run(main())
