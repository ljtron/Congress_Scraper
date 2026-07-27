#!/usr/bin/env python3
"""
State Legislature Bill Scraper
Scrapes bills introduced/passed in state legislatures using the LegiScan API.
Free tier: 30,000 queries/month. Register at https://legiscan.com/legiscan
"""

import argparse
import json
import csv
import sys
import time
from datetime import datetime

import requests


LEGISCAN_API_BASE = "https://api.legiscan.com"

US_STATES = {
    "al": "Alabama", "ak": "Alaska", "az": "Arizona", "ar": "Arkansas",
    "ca": "California", "co": "Colorado", "ct": "Connecticut", "de": "Delaware",
    "fl": "Florida", "ga": "Georgia", "hi": "Hawaii", "id": "Idaho",
    "il": "Illinois", "in": "Indiana", "ia": "Iowa", "ks": "Kansas",
    "ky": "Kentucky", "la": "Louisiana", "me": "Maine", "md": "Maryland",
    "ma": "Massachusetts", "mi": "Michigan", "mn": "Minnesota", "ms": "Mississippi",
    "mo": "Missouri", "mt": "Montana", "ne": "Nebraska", "nv": "Nevada",
    "nh": "New Hampshire", "nj": "New Jersey", "nm": "New Mexico", "ny": "New York",
    "nc": "North Carolina", "nd": "North Dakota", "oh": "Ohio", "ok": "Oklahoma",
    "or": "Oregon", "pa": "Pennsylvania", "ri": "Rhode Island", "sc": "South Carolina",
    "sd": "South Dakota", "tn": "Tennessee", "tx": "Texas", "ut": "Utah",
    "vt": "Vermont", "va": "Virginia", "wa": "Washington", "wv": "West Virginia",
    "wi": "Wisconsin", "wy": "Wyoming", "dc": "District of Columbia",
}

LEGISCAN_STATUS = {
    "1": "Introduced", "2": "Engrossed", "3": "Enrolled",
    "4": "Passed", "5": "Vetoed", "6": "Failed",
}


def get_api_key():
    import os
    key = os.environ.get("LEGISCAN_API_KEY", "")
    if not key:
        print("Error: LEGISCAN_API_KEY environment variable not set.")
        print("Get a free key at https://legiscan.com/legiscan")
        print("Then run: export LEGISCAN_API_KEY=your_key")
        sys.exit(1)
    return key


def api_request(api_key, op, retries=5, **params):
    """Make a LegiScan API request with retry logic."""
    params = {"key": api_key, "op": op, **params}
    for attempt in range(retries):
        try:
            resp = requests.get(LEGISCAN_API_BASE, params=params, timeout=30)
            if resp.status_code == 429:
                wait = 60 * (attempt + 1)
                print(f"  Rate limited. Waiting {wait}s...")
                time.sleep(wait)
                continue
            if resp.status_code in (404, 500, 502, 503):
                print(f"  Server error {resp.status_code}. Attempt {attempt + 1}/{retries}")
                time.sleep(2 ** (attempt + 1))
                continue
            if resp.status_code != 200:
                print(f"  HTTP {resp.status_code}: {resp.text[:200]}")
                return None
            data = resp.json()
            if data.get("status") != "OK":
                print(f"  API error: {data}")
                return None
            return data
        except requests.exceptions.ConnectionError:
            wait = 2 ** (attempt + 1)
            print(f"  Connection error. Attempt {attempt + 1}/{retries}. Retrying in {wait}s...")
            time.sleep(wait)
        except requests.exceptions.Timeout:
            print(f"  Timeout. Attempt {attempt + 1}/{retries}")
            time.sleep(2 ** (attempt + 1))
    print(f"  Failed after {retries} attempts")
    return None


def get_sessions(api_key, state):
    """Get available sessions for a state."""
    data = api_request(api_key, "getSessionList", state=state)
    if not data:
        return []
    return data.get("sessions", [])


def get_master_list(api_key, session_id):
    """Get the master bill list for a session."""
    data = api_request(api_key, "getMasterList", id=session_id)
    if not data:
        return None, {}
    masterlist = data.get("masterlist", {})
    return data.get("session", {}), masterlist


def get_bill_detail(api_key, bill_id):
    """Get detailed bill information."""
    data = api_request(api_key, "getBill", id=bill_id)
    if not data:
        return None
    return data.get("bill", {})


def normalize_bill(bill, session_info, state_abbr):
    """Normalize a LegiScan bill to a consistent schema."""
    status_code = str(bill.get("status", ""))
    status_date = bill.get("status_date", "")
    last_action_date = bill.get("last_action_date", "")

    sponsors = []
    for s in bill.get("sponsors", []):
        name = s.get("name", "")
        party = s.get("party", "")
        district = s.get("district", "")
        if name:
            parts = [name]
            if party:
                parts.append(f"({party})")
            if district:
                parts.append(f"Dist. {district}")
            sponsors.append(" ".join(parts))

    subjects = []
    for subj in bill.get("subjects", []):
        if isinstance(subj, dict):
            subjects.append(subj.get("subject_name", ""))
        else:
            subjects.append(str(subj))

    return {
        "state": state_abbr,
        "jurisdiction": US_STATES.get(state_abbr, state_abbr),
        "session": session_info.get("session_name", ""),
        "billId": bill.get("bill_number", ""),
        "title": bill.get("title", ""),
        "description": bill.get("description", ""),
        "chamber": "upper" if bill.get("chamber", "").lower() in ("senate", "s") else "lower",
        "introducedDate": bill.get("status_date", ""),
        "latestActionDate": last_action_date,
        "latestActionText": bill.get("last_action", ""),
        "sponsors": "; ".join(sponsors),
        "subjects": "; ".join(filter(None, subjects)),
        "status": LEGISCAN_STATUS.get(status_code, f"Unknown ({status_code})"),
        "statusCode": status_code,
        "url": bill.get("url", ""),
        "legiscanId": bill.get("bill_id", ""),
    }


class ProgressiveWriter:
    def __init__(self, output_format, output_file):
        if not output_file:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"state_bills_{ts}"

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
    parser = argparse.ArgumentParser(
        description="Scrape bills from state legislatures via LegiScan API",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
Examples:
  %(prog)s --states ca tx ny
  %(prog)s --states pa --status introduced
  %(prog)s --states ca --status 4 --chamber upper
  %(prog)s --states all --subject "health" -f csv -o all_health_bills
  %(prog)s --states ny --session 2023 --bill-limit 100
  %(prog)s --states ca --introduced-after 2024-01-01
  %(prog)s --states ca tx --introduced-after 2024-01-01 --status introduced

Status codes (LegiScan):
  1=Introduced  2=Engrossed  3=Enrolled  4=Passed  5=Vetoed  6=Failed

Available states:
{', '.join(sorted(US_STATES.keys()))}
        """,
    )

    parser.add_argument("--states", "-s", nargs="+", required=True,
                        help="State abbreviations (e.g. ca tx ny) or 'all'")
    parser.add_argument("--status", choices=["1", "2", "3", "4", "5", "6"],
                        help="Filter by status code (1=Introduced, 4=Passed, etc.)")
    parser.add_argument("--chamber", "-c", choices=["upper", "lower"],
                        help="Filter by chamber (upper=senate, lower=house)")
    parser.add_argument("--session", help="Filter by session year (e.g. '2023' or '2023-2024')")
    parser.add_argument("--subject", help="Search bills by subject/keyword")
    parser.add_argument("--introduced-after", dest="introduced_after",
                        help="Only include bills introduced after this date (YYYY-MM-DD)")
    parser.add_argument("--introduced-before", dest="introduced_before",
                        help="Only include bills introduced before this date (YYYY-MM-DD)")
    parser.add_argument("--bill-limit", type=int, dest="bill_limit",
                        help="Max bills to fetch per state (default: all)")
    parser.add_argument("--format", "-f", choices=["json", "csv", "jsonl"], default="json",
                        help="Output format (default: json)")
    parser.add_argument("--output", "-o", help="Output filename (without extension)")
    parser.add_argument("--list-states", action="store_true",
                        help="List all available states and exit")
    parser.add_argument("--list-sessions", action="store_true",
                        help="List sessions for each state and exit")
    parser.add_argument("--list-statuses", action="store_true",
                        help="List status codes and exit")

    args = parser.parse_args()

    if args.list_states:
        for abbr, name in sorted(US_STATES.items()):
            print(f"  {abbr.upper():2s} - {name}")
        return

    if args.list_statuses:
        print("LegiScan Status Codes:")
        for code, name in LEGISCAN_STATUS.items():
            print(f"  {code} - {name}")
        return

    api_key = get_api_key()

    if args.states == ["all"]:
        states = list(US_STATES.keys())
    else:
        states = []
        for s in args.states:
            s_lower = s.lower()
            if s_lower not in US_STATES:
                print(f"Error: Unknown state '{s}'. Use --list-states to see available states.")
                sys.exit(1)
            states.append(s_lower)

    if args.list_sessions:
        for state in states:
            print(f"\n{US_STATES.get(state, state)}:")
            sessions = get_sessions(api_key, state)
            for s in sessions:
                tag = s.get("session_tag", "")
                name = s.get("session_name", "")
                sid = s.get("session_id", "")
                print(f"  ID: {sid} | {name} ({tag})")
        return

    writer = ProgressiveWriter(args.format, args.output)
    total_all_states = 0

    for state in states:
        print(f"\nFetching {US_STATES.get(state, state)}...")

        sessions = get_sessions(api_key, state)
        if not sessions:
            print(f"  No sessions found for {state}")
            continue

        target_session = None
        if args.session:
            for s in sessions:
                name = s.get("session_name", "")
                tag = s.get("session_tag", "")
                year_start = str(s.get("year_start", ""))
                year_end = str(s.get("year_end", ""))
                sid = str(s.get("session_id", ""))
                if (args.session in name or args.session == year_start or
                    args.session == year_end or args.session == tag or
                    args.session == sid):
                    target_session = s
                    break
            if not target_session:
                print(f"  Session '{args.session}' not found. Available sessions:")
                for s in sessions:
                    print(f"    {s.get('session_name')} ({s.get('session_tag')})")
                continue
        else:
            target_session = sessions[0]

        session_id = target_session.get("session_id")
        session_name = target_session.get("session_name", "")
        print(f"  Session: {session_name} (ID: {session_id})")

        _, masterlist = get_master_list(api_key, session_id)
        if not masterlist:
            print(f"  No bills found for {state}")
            continue

        print(f"  Found {len(masterlist)} bills in master list")

        count = 0
        for key, summary in masterlist.items():
            if args.bill_limit and count >= args.bill_limit:
                print(f"  Reached bill limit ({args.bill_limit})")
                break

            bill_number = summary.get("number", "")
            bill_status = str(summary.get("status", ""))
            status_date = summary.get("status_date", "")

            if args.status and bill_status != args.status:
                continue
            if args.introduced_after and status_date < args.introduced_after:
                continue
            if args.introduced_before and status_date > args.introduced_before:
                continue

            if args.subject:
                desc = (summary.get("title", "") + " " + summary.get("description", "")).lower()
                if args.subject.lower() not in desc:
                    continue

            bill_id = summary.get("bill_id")
            detail = get_bill_detail(api_key, bill_id)
            if not detail:
                continue

            if args.chamber:
                bill_chamber = detail.get("chamber", "").lower()
                if bill_chamber in ("senate", "s"):
                    bill_chamber = "upper"
                elif bill_chamber in ("house", "h"):
                    bill_chamber = "lower"
                if bill_chamber != args.chamber:
                    continue

            normalized = normalize_bill(detail, target_session, state)
            writer(normalized)
            count += 1

            if count % 50 == 0:
                print(f"  Progress: {count} bills processed...")

        total_all_states += count
        print(f"  Wrote {count} bills for {US_STATES.get(state, state)}")

    writer.close()
    print(f"\nTotal: {total_all_states} bills across {len(states)} state(s)")


if __name__ == "__main__":
    main()
