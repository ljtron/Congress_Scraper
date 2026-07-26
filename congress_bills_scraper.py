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

    for attempt in range(5):
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
            if resp.status_code == 429:
                wait = 60 * (attempt + 1)
                print(f"  Rate limited. Waiting {wait}s...")
                time.sleep(wait)
                continue
            if resp.status_code in (404, 500, 502, 503):
                if attempt < 4:
                    wait = 15 * (attempt + 1)
                    print(f"  HTTP {resp.status_code}. Retrying in {wait}s... (attempt {attempt+1}/5)")
                    time.sleep(wait)
                    continue
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.HTTPError as e:
            if resp.status_code == 403:
                print("  403 Forbidden - check your API key or try again later.")
                print(f"  Request URL: {resp.url}")
                sys.exit(1)
            if attempt < 4:
                time.sleep(10)
                continue
            raise
        except requests.exceptions.ConnectionError:
            wait = 15 * (attempt + 1)
            print(f"  Connection error. Retrying in {wait}s... (attempt {attempt+1}/5)")
            time.sleep(wait)
        except requests.exceptions.Timeout:
            wait = 10 * (attempt + 1)
            print(f"  Timeout. Retrying in {wait}s... (attempt {attempt+1}/5)")
            time.sleep(wait)

    print("  Failed after 5 attempts.")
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


def scrape_bills(congress, bill_types, api_key, writer, detail=False, resume_file=None):
    total = 0
    skip_types = set()
    skip_offsets = {}

    if resume_file and os.path.exists(resume_file):
        print(f"Resuming from {resume_file}...")
        if resume_file.endswith(".jsonl"):
            with open(resume_file) as f:
                for line in f:
                    bill = json.loads(line)
                    if bill.get("congress") == congress:
                        skip_types.add(bill.get("billType", "").lower())
        elif resume_file.endswith(".json"):
            with open(resume_file) as f:
                data = json.load(f)
                for bill in data:
                    if bill.get("congress") == congress:
                        skip_types.add(bill.get("billType", "").lower())
        elif resume_file.endswith(".csv"):
            with open(resume_file) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if int(row.get("congress", 0)) == congress:
                        skip_types.add(row.get("billType", "").lower())
        print(f"  Already scraped for Congress {congress}: {', '.join(sorted(skip_types)) if skip_types else 'none'}")

    for bt in bill_types:
        if bt in skip_types:
            print(f"\nSkipping {bt.upper()} (already scraped)")
            continue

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
                writer(record)
                count += 1
                total += 1

            print(f"  Fetched {count} {bt.upper()} bills so far...")

            pagination = data.get("pagination", {})
            next_offset = pagination.get("next")
            if not next_offset or len(bills) < MAX_PER_PAGE:
                break
            offset = next_offset
            time.sleep(0.5)

    print(f"\nTotal bills collected: {total}")
    return total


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


class ProgressiveWriter:
    def __init__(self, output_format, output_file):
        if not output_file:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"congress_bills_{ts}"

        self.output_format = output_format
        self.count = 0

        if output_format == "json":
            self.path = f"{output_file}.json"
            self._file = open(self.path, "w")
            self._file.write("[\n")
            self._write = self._write_json
        elif output_format == "csv":
            self.path = f"{output_file}.csv"
            self._file = open(self.path, "w", newline="")
            self._writer = None
            self._write = self._write_csv
        elif output_format == "jsonl":
            self.path = f"{output_file}.jsonl"
            self._file = open(self.path, "w")
            self._write = self._write_jsonl
        else:
            raise ValueError(f"Unknown format: {output_format}")

    def __call__(self, bill):
        self._write(bill)
        self.count += 1

    def _write_json(self, bill):
        if self.count > 0:
            self._file.write(",\n")
        json.dump(bill, self._file, indent=2)
        self._file.flush()

    def _write_csv(self, bill):
        if self._writer is None:
            self._writer = csv.DictWriter(self._file, fieldnames=bill.keys())
            self._writer.writeheader()
        self._writer.writerow(bill)
        self._file.flush()

    def _write_jsonl(self, bill):
        self._file.write(json.dumps(bill) + "\n")
        self._file.flush()

    def close(self):
        if self.output_format == "json":
            self._file.write("\n]\n")
        self._file.close()
        print(f"Saved {self.count} bills to {self.path}")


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
    parser.add_argument("--resume", help="Resume from an existing output file (skips already-scraped bill types)")
    args = parser.parse_args()

    api_key = args.api_key or get_api_key()
    bill_types = BILL_TYPES if args.all_types else args.types

    writer = ProgressiveWriter(args.format, args.output)
    try:
        if args.min_congress:
            for c in range(args.min_congress, args.congress + 1):
                print(f"\n{'='*50}")
                print(f"Congress {c}")
                print(f"{'='*50}")
                scrape_bills(c, bill_types, api_key, writer, detail=args.detail, resume_file=args.resume)
        else:
            scrape_bills(args.congress, bill_types, api_key, writer, detail=args.detail, resume_file=args.resume)
    finally:
        writer.close()


if __name__ == "__main__":
    main()
