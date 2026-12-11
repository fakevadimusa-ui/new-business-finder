"""leads.csv -> call-sheet.html : one page, best leads first, tap-to-call phones, mailto emails.
Only rows whose Website column is NO or WEAK (or still blank) are shown; HAS and skip are hidden.
Usage: python3 finder/make_call_sheet.py [leads.csv] [call-sheet.html]"""
import csv, html, sys
src = sys.argv[1] if len(sys.argv) > 1 else "leads.csv"
dst = sys.argv[2] if len(sys.argv) > 2 else "call-sheet.html"
rows = [r for r in csv.DictReader(open(src, newline=""))
        if r.get("Wave") != "skip" and r.get("Website", "").upper().rstrip("?") in ("", "NO", "WEAK")]
rows.sort(key=lambda r: (r.get("Website", "") == "", r.get("Wave", "")))  # checked NO/WEAK first
def cell(r, *ks):
    for k in ks:
        if r.get(k): return r[k]
    return ""
trs = []
for r in rows:
    ph, em = cell(r, "Phone"), cell(r, "Email")
    tel = "".join(c for c in ph if c.isdigit())
    trs.append("<tr><td><input type=checkbox></td><td><b>{}</b><br><small>{}</small></td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td contenteditable></td></tr>".format(
        html.escape(cell(r, "Business_Name", "Name")), html.escape(cell(r, "License_Category", "Business_Type", "Category")),
        html.escape(cell(r, "Business_Address", "Address") + (" — " + r["Owner_Name"] if r.get("Owner_Name") else "") + (" — " + r["Contact_Name"] if r.get("Contact_Name") else "")),
        f'<a href="tel:{tel}">{html.escape(ph)}</a>' if tel else "",
        f'<a href="mailto:{html.escape(em)}">{html.escape(em)}</a>' if em else "",
        html.escape((r.get("Website") or "not checked") + " " + r.get("Notes", ""))))
open(dst, "w").write(f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Call sheet</title><style>body{{font:15px system-ui;margin:16px;background:#0f172a;color:#e2e8f0}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #334155;padding:8px;text-align:left;vertical-align:top}}
a{{color:#38bdf8}}small{{color:#94a3b8}}th{{background:#1e293b;position:sticky;top:0}}</style>
<h1>New businesses with no real website ({len(rows)})</h1>
<table><tr><th></th><th>Business</th><th>Address</th><th>Phone</th><th>Email</th><th>Website check</th><th>My notes</th></tr>
{''.join(trs)}</table>""")
print(dst, len(rows), "leads")
