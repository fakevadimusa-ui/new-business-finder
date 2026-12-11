#!/usr/bin/env python3
"""Nixa, MO: turn the city's monthly business-license reports into nearby_nixa.csv.

Reports live in downloads/nixa (PDF "Business comparison Report" + XLSX "Business License Report").
Each report lists that month's NEW licenses: business name, address, description.
"""
import csv
import sys
import glob
import os
import re

import openpyxl
from pypdf import PdfReader

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "downloads")  # folder of monthly PDF/XLSX reports
OUT = sys.argv[2] if len(sys.argv) > 2 else "new_businesses.csv"
FIELDS = ["City", "Report_Month", "Business_Name", "Business_Address", "Business_Type",
          "Home_or_Commercial", "Source_File"]

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
# Files whose month isn't in the name (checked by upload date on nixa.com)
MONTH_BY_FILE = {
    "Copy-of-December-Business-comparison-Report.pdf": "2025-12",
    "Copy-of-Copy-of-january-Business-comparison-Report.pdf": "2026-01",
    "Business-comparison-Report.pdf": "2026-03",          # uploaded Apr 24 2026
    "Copy-of-Business-comparison-Report-April.pdf": "2026-04",
    "Business-comparison-Report-May.pdf": "2026-05",
    "Business-License-Report-July.xlsx": "2026-07",
    "Business-License-Report-July-1.xlsx": "2026-07",
    "Business-comparison-Report-August.pdf": "2026-08",
    "Copy-of-Business-comparison-Report-September.pdf": "2026-09",
    "Business-License-Report.xlsx": "2026-10",             # uploaded Nov 20 2026
}


def rows_from_pdf(path):
    out = []
    for page in PdfReader(path).pages:
        lines = [l for l in page.extract_text(extraction_mode="layout").splitlines() if l.strip()]
        out += [re.split(r"\s{3,}", l.strip()) for l in lines]
    return out


def rows_from_xlsx(path):
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    return [[str(c).strip() for c in r if c is not None and str(c).strip()]
            for r in ws.iter_rows(values_only=True)]


def parse(rows, month, fname):
    recs, kind, pending_name = [], None, None
    for parts in rows:
        if not parts:
            continue
        if parts[0].lower().startswith("business name"):
            kind = "Home-based" if "resid" in " ".join(parts).lower() else "Commercial"
            continue
        if kind is None or "business license report" in " ".join(parts).lower():
            continue
        if len(parts) == 1:          # a name that wrapped onto its own line
            pending_name = parts[0]
            continue
        if len(parts) == 2 and pending_name:   # address + type, name was on the line before
            parts = [pending_name] + parts
        pending_name = None
        name, addr = parts[0], parts[1]
        btype = " ".join(parts[2:])
        m = re.match(r"^([A-Z][A-Za-z .]+,\s*[A-Z]{2}\.?)\s+(.*)$", btype)
        if m:  # "Fair Grove, MO. Pest Control" -> city goes with the address
            addr, btype = f"{addr} {m.group(1)}", m.group(2)
        recs.append({"City": "Nixa", "Report_Month": month, "Business_Name": name,
                     "Business_Address": re.sub(r"\s+", " ", addr), "Business_Type": btype,
                     "Home_or_Commercial": kind, "Source_File": fname})
    return recs


def main():
    seen, all_recs = set(), []
    for path in sorted(glob.glob(os.path.join(SRC, "*"))):
        fname = os.path.basename(path)
        month = MONTH_BY_FILE.get(fname)
        if not month:
            print(f"skip (unknown month): {fname}")
            continue
        rows = rows_from_pdf(path) if fname.endswith(".pdf") else rows_from_xlsx(path)
        recs = parse(rows, month, fname)
        new = 0
        for r in recs:
            key = re.sub(r"[^a-z0-9]", "", r["Business_Name"].lower())
            if key not in seen:
                seen.add(key)
                all_recs.append(r)
                new += 1
        print(f"{month}  {fname}: {len(recs)} rows, {new} new")
    all_recs.sort(key=lambda r: r["Report_Month"])
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(all_recs)
    print(f"Nixa: {len(all_recs)} businesses -> {OUT}")


if __name__ == "__main__":
    main()
