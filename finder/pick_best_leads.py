"""Sort new_businesses.csv into waves (who to check first) -> leads.csv
wave 1 = customer-facing local shops (best website buyers), 2 = services with a business name,
3 = contractors, 2-person = one person's name only, skip = chains / not sellable / owner out of state.
Usage: python3 finder/pick_best_leads.py [new_businesses.csv] [leads.csv] [--state MO]
Works with any CSV that has a business-name column; category/owner-address columns are used if present."""
import csv, re, sys
from collections import Counter
args = [a for a in sys.argv[1:] if not a.startswith("--")]
src = args[0] if args else "new_businesses.csv"
dst = args[1] if len(args) > 1 else "leads.csv"
state = sys.argv[sys.argv.index("--state") + 1].upper() if "--state" in sys.argv else None
rows = list(csv.DictReader(open(src, newline="")))
def col(r, *names):
    for n in names:
        for k in r:
            if k.lower().replace(" ", "_") == n.lower():
                return (r[k] or "").strip()
    return ""
CHAINS = ['PANCHEROS','HAWAIIAN BROS','7 BREW','CLUB PILATES','DUTCH BROS','SONIC','TACO BELL','MCDONALD','SUBWAY',
          'STARBUCKS','DOLLAR','WALGREEN','CVS','JIMMY JOHN','SCOOTER','CRUMBL','PAPA','DOMINO','WENDY','ARBY','CHICK',
          'RAISING CANE','WINGSTOP','HOBBY LOBBY','ULTA','PLANET FITNESS','ORANGETHEORY','GREAT CLIPS','SPORT CLIPS',
          'SUPERCUTS','H&R BLOCK','STATE FARM','ALLSTATE','FARMERS','EDWARD JONES','HOLIDAY INN','HAMPTON','MARRIOTT',
          'HILTON','TROPICAL SMOOTHIE']
SKIP_CATS = ['DISTRIBUTOR','MOTELS','LIQUOR','INSURANCE','APARTMENTS','OFFICE BUILDINGS','GROUP HOME','COIN-OPERATED',
             'MANUFACTURERS','INVESTMENT','LOAN','TRUCKING','WHOLESALE','REAL ESTATE']
W1 = ['RESTAURANT','RETAIL','CLEANING','MASSAGE','FLORIST','BEAUTY','BARBER','REPAIR','PHOTOGRAPHER','EXERCISE','CATERER',
      'PEST','PLUMBING','TREE','LAUNDR','TAILOR','AUTO','RENTAL','NURSER','OPTICAL','MOVING','TRAVEL','FOOD','SALON','SPA']
BIZWORD = re.compile(r"\b(LLC|INC|CO|COMPANY|SERVICES?|STUDIO|SALON|SPA|ACADEMY|COUNSELING|CLEANING|DESIGNS?|COACHING|"
                     r"WELLNESS|INSPECTION|TATTOO|LASH|NAILS?|BEAUTY|HAIR|AESTHETICS?|MASSAGE|FITNESS|PHOTOGRAPHY|"
                     r"CONSULTING|SOLUTIONS|GROUP|&|MOVEMENT|THERAPY|CARE|BARBER|BROWS?|SKIN|MEDSPA|VENTURES|TRAINING)\b", re.I)
out = []
for r in rows:
    name = col(r, "business_name", "name").upper()
    cat = col(r, "license_category", "business_type", "category", "type").upper()
    owner_addr = col(r, "owner_address").upper()
    far = bool(state and owner_addr and not re.search(rf"\b{state}\b", owner_addr))
    if not name or any(c in name for c in CHAINS) or any(c in cat for c in SKIP_CATS) or far:
        wave = "skip"
    elif any(c in cat for c in W1) or (not cat and BIZWORD.search(name)):
        wave = "1"
    elif cat.startswith("CONTRACTOR") or "ALARM" in cat:
        wave = "3"
    else:
        wave = "2" if BIZWORD.search(name) else "2-person"
    out.append({"Wave": wave, "Website": "", "Phone": col(r, "phone", "phone_number", "owner_phone", "business_phone"),
                "Email": col(r, "email"), "Notes": "", **r})
order = {"1": 0, "2": 1, "3": 2, "2-person": 3, "skip": 4}
out.sort(key=lambda x: order[x["Wave"]])
with open(dst, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
print(dst, dict(Counter(x["Wave"] for x in out)))
