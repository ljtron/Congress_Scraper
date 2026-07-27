#!/usr/bin/env python3
"""
Query Congress bills from local files or live via the Congress.gov API.
"""

import os
import sys
import json
import csv
import re
import time
import argparse
from datetime import datetime

try:
    import requests
except ImportError:
    pass

API_BASE = "https://api.congress.gov/v3"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
}
BILL_TYPES = ["hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres"]

THESAURUS = {
    "climate": ["climate", "global warming", "greenhouse gas", "carbon", "emission", "methane", "clean energy", "renewable", "decarboniz", "net zero", "paris agreement"],
    "environment": ["environment", "pollution", "conservation", "ecosystem", "biodiversity", "wildlife", "endangered species", "habitat", "forest", "national park", "wildfire"],
    "health": ["health", "medical", "medicare", "medicaid", "healthcare", "hospital", "disease", "public health", "mental health", "pharmaceutical", "drug", "prescription", "vaccine", "pandemic", "epidemic"],
    "veterans": ["veteran", "veterans", "military", "armed forces", "department of veterans", "va ", "troops", "service member", "combat", "disability compensation"],
    "education": ["education", "school", "student", "teacher", "university", "college", "academic", "literacy", "scholarship", "financial aid", "pell grant", "k-12", "higher education"],
    "tax": ["tax", "taxation", "revenue", "irs", "income tax", "tax credit", "tax rate", "taxpayers", "taxation", "estate tax", "payroll tax", "sales tax"],
    "immigration": ["immigration", "immigrant", "visa", "border", "asylum", "refugee", "deportation", "undocumented", "daca", "citizenship", "naturalization", "customs"],
    "defense": ["defense", "defence", "military", "pentagon", "department of defense", "nato", "weapons", "nuclear", "missile", "cybersecurity", "intelligence", "army", "navy", "air force", "marines"],
    "trade": ["trade", "tariff", "import", "export", "commerce", "trade agreement", "trade deal", "free trade", "trade deficit", "sanctions", "customs duty"],
    "technology": ["technology", "cyber", "artificial intelligence", "ai ", "machine learning", "data privacy", "broadband", "internet", "telecommunications", "encryption", "digital", "software", "robot"],
    "agriculture": ["agriculture", "farming", "crop", "livestock", "food safety", "usda", "rural", "farm", "agricultural", "nutrition", "food stamp", "snap ", "ethanol"],
    "infrastructure": ["infrastructure", "highway", "bridge", "road", "transportation", "water system", "electric grid", "dam", "transit", "public works", "broadband", "airport", "railroad", "rail "],
    "energy": ["energy", "oil", "gas", "petroleum", "solar", "wind", "nuclear power", "natural gas", "pipeline", "refinery", "electric", "grid", "fossil fuel"],
    "housing": ["housing", "rent", "mortgage", "homelessness", "affordable housing", "property", "real estate", "foreclosure", "tenant", "landlord", "section 8", "hud "],
    "labor": ["labor", "worker", "wage", "minimum wage", "union", "employment", "job", "workforce", "unemployment", "occupational", "osha", "payroll", "worker right", "collective bargaining", "strike", "labor union", "fair labor", "overtime", "child labor", "workplace safety", "wrongful termination", "retaliatory discharge", "whistleblower", "labor standard", "family leave", "sick leave", "paid leave", "minimum wage", "living wage", "equal pay", "pay equity", "misclassification", "gig worker", "independent contractor", "worker compensation", "unemployment insurance", "job training", "apprenticeship", "labor trafficking", "forced labor", "wage theft"],
    "finance": ["finance", "banking", "wall street", "securities", "stock", "investment", "bank ", "credit", "loan", "insur", "pension", "retirement", "social security"],
    "justice": ["justice", "criminal", "prison", "incarcerat", "sentencing", "policing", "law enforcement", "court", "judge", "prosecution", "bail", "parole", "probation"],
    "civil rights": ["civil right", "discrimination", "equality", "voting right", "equal protection", "civil liberties", "privacy right", "constitutional", "racial", "gender equality", "lgbtq", "disability right"],
    "gun": ["gun", "firearm", "weapon", "second amendment", "nra ", "ammunition", "shooting", "gun control", "gun safety", "concealed carry", "background check"],
    "abortion": ["abortion", "reproductive", "pro-choice", "pro-life", "roe v wade", "planned parenthood", "contraception", "pregnancy", "fetal", "late-term"],
    "foreign policy": ["foreign policy", "diplomacy", "diplomat", "embassy", "sanction", "foreign aid", "state department", "united nations", "treaty", "alliance", "nato", "foreign relation"],
    "water": ["water", "drought", "flood", "dam ", "aquatic", "river", "lake", "ocean", "marine", "water quality", "clean water", "water rights", "irrigation"],
    "social security": ["social security", "ssa ", "retirement benefit", "disability insurance", "old age", "survivors insurance", "entitlement"],
    "budget": ["budget", "appropriation", "spending", "debt ceiling", "deficit", "fiscal", "government funding", "continuing resolution", "omnibus", "sequester"],
}


def expand_term(term, thesaurus=None):
    terms = {}
    terms.update(THESAURUS)
    if thesaurus:
        terms.update(thesaurus)
    lower = term.lower()
    if lower in terms:
        return terms[lower]
    for key, synonyms in terms.items():
        if lower in key or key in lower:
            return synonyms
    for key, synonyms in terms.items():
        for syn in synonyms:
            if lower in syn or syn in lower:
                return synonyms
    return [term]


def get_api_key():
    key = os.environ.get("CONGRESS_API_KEY", "")
    if not key:
        key = "DEMO_KEY"
    return key


def api_fetch(api_key, endpoint, params=None):
    url = f"{API_BASE}/{endpoint}"
    p = {"api_key": api_key, "format": "json", "limit": 250}
    if params:
        p.update(params)
    for attempt in range(3):
        try:
            resp = requests.get(url, params=p, headers=HEADERS, timeout=30)
            if resp.status_code == 429:
                print("  Rate limited. Waiting 60s...")
                time.sleep(60)
                continue
            if resp.status_code in (404, 500, 502, 503):
                if attempt < 2:
                    time.sleep(10 * (attempt + 1))
                    continue
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.HTTPError:
            if resp.status_code == 403:
                print("  403 Forbidden - check your API key.")
                sys.exit(1)
            if attempt < 2:
                time.sleep(5)
                continue
            return {}
        except requests.exceptions.ConnectionError:
            time.sleep(10)
        except requests.exceptions.Timeout:
            time.sleep(5)
    return {}


def api_query_bill(api_key, congress, bill_type, bill_number):
    endpoint = f"bill/{congress}/{bill_type}/{bill_number}"
    data = api_fetch(api_key, endpoint)
    bill = data.get("bill", {})
    if not bill:
        return None
    return extract_bill(bill)


def api_query_list(api_key, congress=None, bill_type=None, limit=250):
    if congress and bill_type:
        endpoint = f"bill/{congress}/{bill_type}"
    elif congress:
        endpoint = f"bill/{congress}"
    else:
        endpoint = "bill"

    all_bills = []
    offset = 0
    while len(all_bills) < limit:
        data = api_fetch(api_key, endpoint, params={"offset": offset})
        bills = data.get("bills", [])
        if not bills:
            break
        for b in bills:
            all_bills.append(extract_bill(b))
            if len(all_bills) >= limit:
                break
        pagination = data.get("pagination", {})
        next_offset = pagination.get("next")
        if not next_offset or len(bills) < 250:
            break
        offset = next_offset
        time.sleep(0.5)
    return all_bills


def extract_bill(bill):
    return {
        "congress": bill.get("congress"),
        "billType": bill.get("type"),
        "billNumber": bill.get("number"),
        "title": bill.get("title", ""),
        "originChamber": bill.get("originChamber", ""),
        "introducedDate": bill.get("introducedDate", ""),
        "latestActionDate": bill.get("latestAction", {}).get("actionDate", ""),
        "latestActionText": bill.get("latestAction", {}).get("text", ""),
        "updateDate": bill.get("updateDate", ""),
        "url": bill.get("url", ""),
        "policyArea": bill.get("policyArea", {}).get("name", "") if bill.get("policyArea") else "",
    }


def load_bills(input_file):
    ext = os.path.splitext(input_file)[1].lower()
    if ext == ".json":
        with open(input_file) as f:
            return json.load(f)
    elif ext == ".jsonl":
        bills = []
        with open(input_file) as f:
            for line in f:
                line = line.strip()
                if line:
                    bills.append(json.loads(line))
        return bills
    elif ext == ".csv":
        with open(input_file) as f:
            return list(csv.DictReader(f))
    else:
        print(f"Unsupported file type: {ext}")
        sys.exit(1)


def parse_date(s):
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def match_bill(bill, filters):
    for key, op, value in filters:
        bill_val = bill.get(key, "")

        if op == "eq":
            if str(bill_val).lower() != value.lower():
                return False
        elif op == "neq":
            if str(bill_val).lower() == value.lower():
                return False
        elif op == "contains":
            if value.lower() not in str(bill_val).lower():
                return False
        elif op == "not_contains":
            if value.lower() in str(bill_val).lower():
                return False
        elif op == "regex":
            if not re.search(value, str(bill_val), re.IGNORECASE):
                return False
        elif op == "not_regex":
            if re.search(value, str(bill_val), re.IGNORECASE):
                return False
        elif op == "gt":
            if bill_val is None or bill_val == "":
                return False
            if isinstance(bill_val, (int, float)):
                if bill_val <= float(value):
                    return False
            else:
                bv = parse_date(str(bill_val))
                tv = parse_date(value)
                if bv and tv and bv <= tv:
                    return False
        elif op == "gte":
            if bill_val is None or bill_val == "":
                return False
            if isinstance(bill_val, (int, float)):
                if bill_val < float(value):
                    return False
            else:
                bv = parse_date(str(bill_val))
                tv = parse_date(value)
                if bv and tv and bv < tv:
                    return False
        elif op == "lt":
            if bill_val is None or bill_val == "":
                return False
            if isinstance(bill_val, (int, float)):
                if bill_val >= float(value):
                    return False
            else:
                bv = parse_date(str(bill_val))
                tv = parse_date(value)
                if bv and tv and bv >= tv:
                    return False
        elif op == "lte":
            if bill_val is None or bill_val == "":
                return False
            if isinstance(bill_val, (int, float)):
                if bill_val > float(value):
                    return False
            else:
                bv = parse_date(str(bill_val))
                tv = parse_date(value)
                if bv and tv and bv > tv:
                    return False
        elif op == "between":
            low, high = value.split(",", 1)
            bv = parse_date(str(bill_val)) if bill_val else None
            if isinstance(bill_val, (int, float)):
                if not (float(low) <= bill_val <= float(high)):
                    return False
            else:
                lo = parse_date(low.strip())
                hi = parse_date(high.strip())
                if bv and lo and hi and not (lo <= bv <= hi):
                    return False
        elif op == "in":
            allowed = [v.strip().lower() for v in value.split(",")]
            if str(bill_val).lower() not in allowed:
                return False

    return True


def parse_filters(filter_args, expand=False, custom_thesaurus=None):
    filters = []
    for f in filter_args:
        for op_char, op_name in [
            ("!~", "not_contains"),
            ("~=", "regex"),
            ("~", "contains"),
            ("!=", "neq"),
            ("==", "eq"),
            (">=", "gte"),
            ("<=", "lte"),
            (">", "gt"),
            ("<", "lt"),
        ]:
            if op_char in f:
                key, val = f.split(op_char, 1)
                if expand and op_name == "contains":
                    synonyms = expand_term(val, custom_thesaurus)
                    pattern = "|".join(re.escape(s) for s in synonyms)
                    filters.append((key, "regex", pattern))
                elif expand and op_name == "not_contains":
                    synonyms = expand_term(val, custom_thesaurus)
                    pattern = "|".join(re.escape(s) for s in synonyms)
                    filters.append((key, "not_regex", pattern))
                else:
                    filters.append((key, op_name, val))
                break
        else:
            if "=" in f:
                key, val = f.split("=", 1)
                if "," in val and "~" not in f:
                    filters.append((key, "between", val))
                else:
                    filters.append((key, "eq", val))
            else:
                print(f"Invalid filter syntax: {f}")
                sys.exit(1)
    return filters


def print_results(display):
    for b in display:
        print(f"  {b.get('billType','')}-{b.get('billNumber','')} [{b.get('congress','')}] {b.get('title','')[:80]}")
        print(f"    Introduced: {b.get('introducedDate','')}  Latest: {b.get('latestActionDate','')}  {b.get('latestActionText','')[:60]}")
        print()


def save_results(display, output):
    ext = os.path.splitext(output)[1].lower()
    if ext == ".csv":
        with open(output, "w", newline="") as f:
            if display:
                writer = csv.DictWriter(f, fieldnames=display[0].keys())
                writer.writeheader()
                writer.writerows(display)
    elif ext == ".jsonl":
        with open(output, "w") as f:
            for b in display:
                f.write(json.dumps(b) + "\n")
    else:
        with open(output, "w") as f:
            json.dump(display, f, indent=2)
    print(f"Saved to {output}")


def main():
    parser = argparse.ArgumentParser(
        description="Query Congress bills from local files or live API",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Filter operators:
  field==value    Exact match (case-insensitive)
  field!=value    Not equal
  field~value     Contains substring (case-insensitive)
  field!~value    Does not contain
  field=value     Regex match
  field>value     Greater than (number or date)
  field>=value    Greater than or equal
  field<value     Less than
  field<=value    Less than or equal
  field=low,high  Between (date or number range)
  field=a,b,c     In list of values

Local file examples:
  %(prog)s bills.csv --filter title~climate
  %(prog)s bills.csv --filter congress==118 --filter billType==hr
  %(prog)s bills.csv --filter "introducedDate>=2024-01-01" -F "introducedDate<=2024-12-31"

API examples (use --api flag, input file is optional):
  %(prog)s --api -l 10
  %(prog)s --api --congress 118 --types hr -l 20
  %(prog)s --api --congress 119 --types hr -F title~climate -l 10
  %(prog)s --api --congress 118 --types hr -F "introducedDate>=2024-01-01" -c title,billNumber
  %(prog)s --api --bill 118/hr/3076
  %(prog)s --api --bill 119/s/123

Expand examples (--expand broadens ~ searches with synonyms):
  %(prog)s bills.csv -E -F title~climate
  %(prog)s bills.csv -E -F title~veterans
  %(prog)s bills.csv -E -F title~education -F congress==118
  %(prog)s bills.csv --list-synonyms
""",
    )
    parser.add_argument("input", nargs="?", help="Input file (JSON, JSONL, or CSV)")
    parser.add_argument("--api", action="store_true", help="Query the Congress.gov API directly")
    parser.add_argument("--api-key", "-k", help="Congress.gov API key (or set CONGRESS_API_KEY env var)")
    parser.add_argument("--congress", type=int, help="Congress number (API mode)")
    parser.add_argument("--types", nargs="+", choices=BILL_TYPES, help="Bill types (API mode)")
    parser.add_argument("--bill", help="Get specific bill: CONGRESS/TYPE/NUMBER (e.g. 118/hr/3076)")
    parser.add_argument("--filter", "-F", action="append", default=[], help="Filter expression (repeatable)")
    parser.add_argument("--columns", "-c", help="Comma-separated columns to show")
    parser.add_argument("--sort", "-s", help="Sort by field name")
    parser.add_argument("--reverse", "-r", action="store_true", help="Sort descending")
    parser.add_argument("--limit", "-l", type=int, default=20, help="Max results (default: 20)")
    parser.add_argument("--count", action="store_true", help="Print only count of matches")
    parser.add_argument("--output", "-o", help="Save results to file")
    parser.add_argument("--list-fields", action="store_true", help="Show available fields and exit")
    parser.add_argument("--expand", "-E", action="store_true",
                        help="Expand ~ searches with synonyms (e.g. title~climate also matches 'carbon', 'greenhouse gas', etc.)")
    parser.add_argument("--thesaurus", "-T",
                        help="Path to custom thesaurus JSON file (field: [synonyms])")
    parser.add_argument("--list-synonyms", action="store_true",
                        help="Show built-in synonym groups and exit")
    args = parser.parse_args()

    if args.list_synonyms:
        print("Built-in synonym groups (used with --expand):\n")
        for topic, words in THESAURUS.items():
            print(f"  {topic:20s}  ->  {', '.join(words[:8])}")
        print(f"\nTotal groups: {len(THESAURUS)}")
        print("\nCustom thesaurus format (JSON file):")
        print('  {"topic": ["synonym1", "synonym2", ...], ...}')
        return

    if not args.api and not args.input:
        parser.error("input file is required unless --api is used")

    if args.api:
        if "requests" not in sys.modules:
            print("Error: 'requests' library required for API mode.")
            print("Install it: pip install requests")
            sys.exit(1)

        api_key = args.api_key or get_api_key()
        if api_key == "DEMO_KEY":
            print("Using DEMO_KEY (30 req/hr). Set --api-key or CONGRESS_API_KEY for higher limits.")

        if args.bill:
            parts = args.bill.split("/")
            if len(parts) != 3:
                print("--bill format: CONGRESS/TYPE/NUMBER (e.g. 118/hr/3076)")
                sys.exit(1)
            congress, bill_type, bill_num = parts
            print(f"Fetching bill {bill_type.upper()}-{bill_num} from Congress {congress}...")
            bill = api_query_bill(api_key, int(congress), bill_type.lower(), int(bill_num))
            if bill:
                print_results([bill])
            else:
                print("Bill not found.")
            return

        bt = args.types[0] if args.types and len(args.types) == 1 else None
        limit = args.limit or 250
        print(f"Querying API (congress={args.congress}, type={bt or 'all'}, limit={limit})...")
        bills = api_query_list(api_key, congress=args.congress, bill_type=bt, limit=limit)
        print(f"Got {len(bills)} bills from API")

    else:
        if not os.path.exists(args.input):
            print(f"File not found: {args.input}")
            sys.exit(1)
        bills = load_bills(args.input)
        print(f"Loaded {len(bills)} bills from {args.input}")

    if args.list_fields:
        if bills:
            print("Available fields:")
            for k in bills[0].keys():
                sample = bills[0].get(k, "")
                print(f"  {k:25s}  (e.g. {str(sample)[:60]})")
        return

    custom_thesaurus = None
    if args.thesaurus:
        if not os.path.exists(args.thesaurus):
            print(f"Thesaurus file not found: {args.thesaurus}")
            sys.exit(1)
        with open(args.thesaurus) as f:
            custom_thesaurus = json.load(f)
        print(f"Loaded custom thesaurus: {len(custom_thesaurus)} groups")

    filters = parse_filters(args.filter, expand=args.expand, custom_thesaurus=custom_thesaurus)
    if filters:
        print("Filters:")
        for key, op, val in filters:
            print(f"  {key} {op} {val}")

    results = [b for b in bills if match_bill(b, filters)]
    print(f"\n{len(results)} matches found")

    if args.sort:
        results.sort(key=lambda b: b.get(args.sort, ""), reverse=args.reverse)
    if args.limit and not args.api:
        results = results[:args.limit]

    if args.count:
        print(len(results))
        return

    if args.columns:
        cols = [c.strip() for c in args.columns.split(",")]
        display = [{k: b.get(k, "") for k in cols} for b in results]
    else:
        display = results

    if args.output:
        save_results(display, args.output)
    else:
        print_results(display)


if __name__ == "__main__":
    main()
