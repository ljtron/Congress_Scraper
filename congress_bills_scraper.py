#!/usr/bin/env python3
"""
US Congress Bills Scraper
Fetches all bills proposed/passed in the US Congress using the official Congress.gov API.
"""

import os
import sys
import json
import time
import csv
import argparse
from datetime import datetime

try:
    import requests
except ImportError:
    print("Installing requests...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

API_BASE = "https://api.congress.gov/v3"
BILL_TYPES = ["hr", "s", "hjres", "sjres", "hconres", "sconres", "hres", "sres"]
MAX_PER_PAGE = 250
DEFAULT_CONGRESS = 119

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
}


def get_api_key():
    key = os.environ.get("CONGRESS_API_KEY", "")
    if not key:
        print("Warning: No CONGRESS_API_KEY set. Using DEMO_KEY (30 req/hr limit).")
        print("Get a free key at https://api.congress.gov/sign-up/")
        key = "DEMO_KEY"
    return key


def fetch_page(api_key, endpoint, offset=0, limit=MAX_PER_PAGE, extra_params=None):
    params = {"api_key": api_key, "offset": offset, "limit": limit, "format": "json"}
    if extra_params:
        params.update(extra_params)
    url = f"{API_BASE}/{endpoint}"

    for attempt in range(3):
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
            if resp.status_code == 429:
                print("  Rate limited. Waiting 60s...")
                time.sleep(60)
                continue
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.HTTPError as e:
            if attempt < 2:
                print(f"  HTTP {resp.status_code}: {resp.text[:200]}")
                if resp.status_code == 403:
                    print("  403 Forbidden - check your API key or try again later.")
                    print(f"  Request URL: {resp.url}")
                    sys.exit(1)
                time.sleep(5)
                continue
            raise
        except requests.exceptions.ConnectionError:
            print(f"  Connection error. Retrying in 10s... (attempt {attempt+1}/3)")
            time.sleep(10)
        except requests.exceptions.Timeout:
            print(f"  Timeout. Retrying in 5s... (attempt {attempt+1}/3)")
            time.sleep(5)

    print("  Failed after 3 attempts.")
    return {}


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


def scrape_bills(congress, bill_types, api_key, detail=False):
    all_bills = []

    for bt in bill_types:
        print(f"\nScraping {bt.upper()} bills from Congress {congress}...")
        offset = 0
        count = 0

        while True:
            endpoint = f"bill/{congress}/{bt}"
            data = fetch_page(api_key, endpoint, offset=offset)
            bills = data.get("bills", [])
            if not bills:
                break

            for bill in bills:
                record = extract_bill(bill)
                if detail:
                    detail_data = fetch_bill_detail(api_key, congress, bt, bill.get("number"))
                    record.update(detail_data)
                all_bills.append(record)
                count += 1

            print(f"  Fetched {count} {bt.upper()} bills so far...")

            pagination = data.get("pagination", {})
            next_offset = pagination.get("next")
            if not next_offset or len(bills) < MAX_PER_PAGE:
                break
            offset = next_offset
            time.sleep(0.5)

    print(f"\nTotal bills collected: {len(all_bills)}")
    return all_bills


def fetch_bill_detail(api_key, congress, bill_type, bill_number):
    endpoint = f"bill/{congress}/{bill_type}/{bill_number}"
    data = fetch_page(api_key, endpoint)
    bill = data.get("bill", {})
    sponsors = bill.get("sponsors", [])
    cosponsors = bill.get("cosponsors", [])
    subjects = bill.get("subjects", {}).get("legislativeSubjects", [])

    return {
        "sponsors": "; ".join(
            f"{s.get('firstName', '')} {s.get('lastName', '')} ({s.get('party', '')}-{s.get('state', '')})"
            for s in (sponsors if isinstance(sponsors, list) else [])
        ),
        "cosponsorCount": len(cosponsors) if isinstance(cosponsors, list) else 0,
        "policyAreaDetail": bill.get("policyArea", {}).get("name", "") if bill.get("policyArea") else "",
        "subjects": "; ".join(s.get("name", "") for s in subjects) if isinstance(subjects, list) else "",
        "introducedDate": bill.get("introducedDate", ""),
    }


def save_output(bills, output_format, output_file):
    if not output_file:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = f"congress_bills_{ts}"

    if output_format == "json":
        path = f"{output_file}.json"
        with open(path, "w") as f:
            json.dump(bills, f, indent=2)
    elif output_format == "csv":
        path = f"{output_file}.csv"
        if bills:
            keys = bills[0].keys()
            with open(path, "w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=keys)
                writer.writeheader()
                writer.writerows(bills)
    elif output_format == "jsonl":
        path = f"{output_file}.jsonl"
        with open(path, "w") as f:
            for bill in bills:
                f.write(json.dumps(bill) + "\n")
    else:
        raise ValueError(f"Unknown format: {output_format}")

    print(f"Saved to {path}")
    return path


def main():
    parser = argparse.ArgumentParser(description="Scrape US Congress bills from Congress.gov API")
    parser.add_argument("--congress", "-c", type=int, default=DEFAULT_CONGRESS,
                        help=f"Congress number (default: {DEFAULT_CONGRESS})")
    parser.add_argument("--types", "-t", nargs="+", default=BILL_TYPES,
                        choices=BILL_TYPES, help="Bill types to scrape")
    parser.add_argument("--all-types", action="store_true", help="Scrape all bill types")
    parser.add_argument("--api-key", "-k", help="Congress.gov API key (or set CONGRESS_API_KEY env var)")
    parser.add_argument("--format", "-f", choices=["json", "csv", "jsonl"], default="json",
                        help="Output format (default: json)")
    parser.add_argument("--output", "-o", help="Output filename (without extension)")
    parser.add_argument("--detail", "-d", action="store_true",
                        help="Fetch detailed info for each bill (slower, more data)")
    parser.add_argument("--min-congress", type=int, help="Scrape a range: from this congress to --congress")
    args = parser.parse_args()

    api_key = args.api_key or get_api_key()
    bill_types = BILL_TYPES if args.all_types else args.types

    if args.min_congress:
        all_bills = []
        for c in range(args.min_congress, args.congress + 1):
            print(f"\n{'='*50}")
            print(f"Congress {c}")
            print(f"{'='*50}")
            bills = scrape_bills(c, bill_types, api_key, detail=args.detail)
            all_bills.extend(bills)
        save_output(all_bills, args.format, args.output)
    else:
        bills = scrape_bills(args.congress, bill_types, api_key, detail=args.detail)
        save_output(bills, args.format, args.output)


if __name__ == "__main__":
    main()
