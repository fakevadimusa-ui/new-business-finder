# Playbook for Claude: New Business Finder

The person running this is NOT a developer. Plain words, short answers. Before you start, list every
manual step they'll need to do (Chrome extension permission, etc.) all at once.

Goal: a call sheet of businesses that opened in their city in the last ~12 months, have **no real
website**, with **phone and email** for each. Best leads first.

## Step 1: Find the city's new-business list
Google "<city> <state> business license search" / "new business licenses" / "<city> smartgovcommunity".
Pick the matching tool:

| What the city has | Tool | Example |
|---|---|---|
| SmartGov portal (`*.smartgovcommunity.com`) | `finder/scrape_smartgov.py --base <portal url> --since MM/DD/YYYY` | Ozark, MO |
| Online license search form with date range (ASP.NET) | `finder/scrape_springfield_style.py` — **copy it and change `URL` + the form field names** to the city's; use `finder/keep_retrying.sh` if the site is flaky | Springfield, MO |
| Monthly PDF/Excel reports of new licenses | download them into `downloads/`, then `finder/parse_monthly_reports.py downloads/ new_businesses.csv` (adjust the column parsing to the city's layout) | Nixa, MO |
| Nothing public | say so; also check the county's site and the state's new-business filings. Offer to draft a records-request email to the city clerk (never send without their yes) | — |

Always run Python as `.venv/bin/python -u ...` (run `./setup.sh` first if `.venv` is missing).
Output must be `new_businesses.csv` with at least a business name column. Test on a 1-week window first.

## Step 2: Sort them
`python3 finder/pick_best_leads.py new_businesses.csv leads.csv --state <2-letter state>`
Removes chains/wholesale/out-of-state owners, ranks wave 1 (shops, food, salons, cleaners) first.

## Step 3: Website check — Google in their Chrome (do NOT use a search API; it got 13 of 22 wrong for us)
Use Claude in Chrome. For each wave 1 → 2 → 3 lead: open `https://www.google.com/search?q=<name>+<city>+<state>`
and read the result **hostnames**. Batch 8–10 per call (store a small extractor in `localStorage` on google.com
and `eval` it each time to save tokens). Write the verdict to the `Website` column of `leads.csv`:
- `HAS` = their own site → not a lead
- `WEAK` = only a free page (Square, Wix free, Linktree, booking app) → good lead
- `NO` = only Facebook / Yelp / directories, or nothing → best lead
- `SKIP` = closed or can't tell
Put the evidence (e.g. "facebook only") in `Notes`.

## Step 4: Phone + email
Phones often come with the license record. If missing, take them from the Google business panel,
Facebook page, or directory listings found in step 3. Emails: Facebook "About", the Google panel,
or a free site's contact page. Only public info. Fill `Phone` / `Email` in `leads.csv`.

## Step 5: Call sheet
`python3 finder/make_call_sheet.py leads.csv call-sheet.html` → open it for them.
Tell them: how many leads, how many have a phone, how many have an email, top 5 to contact first.

## Rules
- Never send an email, text, DM, or form, and never call anyone. Draft only; the person sends.
- No paid APIs or sign-ups without asking.
- Don't commit lead data (the .gitignore already blocks .csv files).
