# US Congress Bills Scraper - User Guide

A toolkit for scraping and querying US Congress bills via the official [Congress.gov API](https://api.congress.gov).

## Table of Contents

- [Setup](#setup)
- [congress_bills_scraper.py](#congress_bills_scraperpy)
  - [Flags](#scraper-flags)
  - [Examples](#scraper-examples)
- [query_bills.py](#query_billspy)
  - [Local Mode](#local-mode)
  - [API Mode](#api-mode)
  - [Query Flags](#query-flags)
  - [Filter Operators](#filter-operators)
  - [Expand with Synonyms](#expand-with-synonyms)
  - [Examples](#query-examples)
- [Bill Types Reference](#bill-types-reference)
- [Troubleshooting](#troubleshooting)

---

## Setup

### Prerequisites

- Python 3.10+
- A Congress.gov API key (free) — sign up at https://api.congress.gov/sign-up/

### Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install requests
```

### API Key

Set your key as an environment variable (recommended):

```bash
export CONGRESS_API_KEY=your_key_here
```

Or pass it directly with `--api-key` / `-k` on every command.

> Without a key, the scripts use `DEMO_KEY` which is limited to **30 requests/hour**. A free key gives you **5,000 requests/hour**.

---

## congress_bills_scraper.py

Scrapes bills from the Congress.gov API and saves them to a file. Bills are written progressively — if the script crashes mid-run, everything collected so far is saved.

### Scraper Flags

| Flag | Short | Default | Description |
|------|-------|---------|-------------|
| `--congress` | `-c` | `119` | Congress number (e.g. `118` for 2023-2024) |
| `--types` | `-t` | all types | Space-separated bill types to scrape |
| `--all-types` | | `false` | Scrape all 8 bill types |
| `--api-key` | `-k` | env var / `DEMO_KEY` | Congress.gov API key |
| `--format` | `-f` | `json` | Output format: `json`, `csv`, or `jsonl` |
| `--output` | `-o` | auto-timestamped | Output filename (without extension) |
| `--detail` | `-d` | `false` | Fetch sponsor, cosponsors, and subjects (slower) |
| `--min-congress` | | | Start of range — scrapes from this congress to `--congress` |
| `--resume` | | | Path to existing output file to resume from |

### Scraper Examples

**Basic scrape — current Congress, all bill types:**

```bash
python congress_bills_scraper.py -k YOUR_KEY
```

**Specific Congress, specific bill types, CSV output:**

```bash
python congress_bills_scraper.py -k YOUR_KEY -c 118 -t hr s -f csv -o house_senate_bills
```

**With detailed info (sponsors, cosponsors, subjects):**

```bash
python congress_bills_scraper.py -k YOUR_KEY -c 118 -t hr -d -f csv -o detailed_bills
```

**Scrape a range of Congresses:**

```bash
python congress_bills_scraper.py -k YOUR_KEY -c 119 --min-congress 115 -f json -o congress_115_119
```

**Resume after a crash or interruption:**

```bash
# First run (crashes at some point)
python congress_bills_scraper.py -k YOUR_KEY -c 119 -f csv -o my_bills

# Resume where it left off
python congress_bills_scraper.py -k YOUR_KEY -c 119 -f csv -o my_bills --resume my_bills.csv
```

**Save as JSONL (one JSON object per line, good for large datasets):**

```bash
python congress_bills_scraper.py -k YOUR_KEY -c 118 -f jsonl -o bills_118
```

### Scraper Output Fields

| Field | Description |
|-------|-------------|
| `congress` | Congress number (e.g. `118`) |
| `billType` | Bill type code (e.g. `HR`, `S`) |
| `billNumber` | Assigned bill number |
| `title` | Full bill title |
| `originChamber` | `House` or `Senate` |
| `introducedDate` | Date introduced (`YYYY-MM-DD`) |
| `latestActionDate` | Date of most recent action |
| `latestActionText` | Text of most recent action |
| `updateDate` | Last update on Congress.gov |
| `url` | Congress.gov URL for the bill |
| `policyArea` | Policy area assigned by CRS |

**Additional fields with `--detail`:**

| Field | Description |
|-------|-------------|
| `sponsors` | Sponsor name, party, and state |
| `cosponsorCount` | Number of cosponsors |
| `policyAreaDetail` | Policy area (more detailed) |
| `subjects` | Legislative subject terms |

---

## query_bills.py

Query bills from a local file (CSV, JSON, JSONL) or directly from the API. Supports flexible filtering, sorting, and output.

### Local Mode

Pass a file path as the first argument:

```bash
python query_bills.py bills.csv
python query_bills.py bills.json
python query_bills.py bills.jsonl
```

### API Mode

Use `--api` to query the Congress.gov API directly. The input file argument becomes optional:

```bash
python query_bills.py --api -k YOUR_KEY -l 10
python query_bills.py --api --congress 118 --types hr -l 20
```

**Look up a specific bill:**

```bash
python query_bills.py --api --bill 118/hr/3076
python query_bills.py --api --bill 119/s/123
```

### Query Flags

| Flag | Short | Default | Description |
|------|-------|---------|-------------|
| `input` | | (positional) | Input file (CSV, JSON, or JSONL) — not required with `--api` |
| `--api` | | `false` | Query the Congress.gov API directly |
| `--api-key` | `-k` | env var / `DEMO_KEY` | Congress.gov API key (API mode) |
| `--congress` | | | Congress number (API mode) |
| `--types` | | | Bill types (API mode) |
| `--bill` | | | Specific bill lookup: `CONGRESS/TYPE/NUMBER` (API mode) |
| `--filter` | `-F` | | Filter expression (repeatable) |
| `--columns` | `-c` | all | Comma-separated columns to display |
| `--sort` | `-s` | | Sort by field name |
| `--reverse` | `-r` | `false` | Sort descending |
| `--limit` | `-l` | `20` | Maximum number of results |
| `--count` | | `false` | Print only the count of matches |
| `--output` | `-o` | | Save results to file (CSV, JSON, or JSONL) |
| `--expand` | `-E` | `false` | Broaden `~` searches to include related synonyms |
| `--thesaurus` | `-T` | | Path to custom thesaurus JSON file for `--expand` |
| `--list-fields` | | | Show available fields and exit |
| `--list-synonyms` | | | Show built-in synonym groups and exit |

### Filter Operators

Filters use the syntax `field operator value`. Multiple `--filter` flags are combined with AND logic.

| Operator | Syntax | Meaning | Example |
|----------|--------|---------|---------|
| `==` | `field==value` | Exact match (case-insensitive) | `congress==118` |
| `!=` | `field!=value` | Not equal | `originChamber!=Senate` |
| `~` | `field~value` | Contains substring | `title~climate` |
| `!~` | `field!~value` | Does not contain | `title!~amendment` |
| `=regex` | `field=value` | Regex match | `title=^(To amend\|A bill to)` |
| `>` | `field>value` | Greater than (number or date) | `billNumber>100` |
| `>=` | `field>=value` | Greater than or equal | `introducedDate>=2024-01-01` |
| `<` | `field<value` | Less than | `billNumber<500` |
| `<=` | `field<=value` | Less than or equal | `latestActionDate<=2024-12-31` |
| `,` | `field=low,high` | Range (date or number) | `introducedDate=2024-01-01,2024-06-30` |
| `in` | `field=a,b,c` | In list of values | `billType=hr,s,hjres` |

### Expand with Synonyms

The `--expand` (`-E`) flag broadens `~` (contains) searches to automatically include related terms. This is useful when you want to find bills about a topic even if they don't use the exact word you searched for.

**Without `--expand`** — matches only the exact substring:

```bash
python query_bills.py bills.csv -F title~climate
# Only matches titles containing "climate"
```

**With `--expand`** — matches the word plus all related synonyms:

```bash
python query_bills.py bills.csv -E -F title~climate
# Matches: "climate", "global warming", "greenhouse gas", "carbon",
#          "emission", "methane", "clean energy", "renewable", etc.
```

**View all built-in synonym groups:**

```bash
python query_bills.py --list-synonyms
```

**Built-in synonym groups:**

| Topic | Synonyms |
|-------|----------|
| `climate` | climate, global warming, greenhouse gas, carbon, emission, methane, clean energy, renewable |
| `environment` | environment, pollution, conservation, ecosystem, biodiversity, wildlife, endangered species |
| `health` | health, medical, medicare, medicaid, healthcare, hospital, disease, public health |
| `veterans` | veteran, veterans, military, armed forces, department of veterans, troops, service member |
| `education` | education, school, student, teacher, university, college, academic, financial aid |
| `tax` | tax, taxation, revenue, IRS, income tax, tax credit, payroll tax |
| `immigration` | immigration, immigrant, visa, border, asylum, refugee, deportation, DACA |
| `defense` | defense, military, pentagon, NATO, weapons, nuclear, cybersecurity, intelligence |
| `trade` | trade, tariff, import, export, commerce, free trade, sanctions |
| `technology` | technology, cyber, artificial intelligence, machine learning, data privacy, broadband |
| `agriculture` | agriculture, farming, crop, livestock, food safety, USDA, ethanol |
| `infrastructure` | infrastructure, highway, bridge, road, transportation, transit, airport, railroad |
| `energy` | energy, oil, gas, petroleum, solar, wind, nuclear power, natural gas, pipeline |
| `housing` | housing, rent, mortgage, homelessness, affordable housing, foreclosure, Section 8 |
| `labor` | labor, worker, wage, union, employment, workplace safety, family leave, equal pay, gig worker, wage theft |
| `finance` | finance, banking, Wall Street, securities, investment, credit, pension, social security |
| `justice` | justice, criminal, prison, sentencing, policing, law enforcement, court, parole |
| `civil rights` | civil rights, discrimination, equality, voting rights, equal protection, LGBTQ |
| `gun` | gun, firearm, weapon, second amendment, NRA, shooting, gun control, background check |
| `abortion` | abortion, reproductive, pro-choice, pro-life, Roe v Wade, contraception |
| `foreign policy` | foreign policy, diplomacy, embassy, foreign aid, State Department, UN, treaty |
| `water` | water, drought, flood, river, lake, ocean, marine, clean water, irrigation |
| `social security` | social security, retirement benefit, disability insurance, survivors insurance |
| `budget` | budget, appropriation, spending, debt ceiling, deficit, fiscal, continuing resolution |

**Custom thesaurus:**

Create a JSON file with your own synonym groups:

```json
{
  "crypto": ["cryptocurrency", "bitcoin", "blockchain", "digital currency", "defi"],
  "space": ["nasa", "space exploration", "satellite", "rocket", "astronaut"],
  "labor": ["labor", "worker", "wage", "union", "strike", "collective bargaining", "workplace safety"]
}
```

```bash
python query_bills.py bills.csv -E -F title~crypto -T my_thesaurus.json
```

**Combine expand with other filters:**

```bash
# Labor bills from Congress 118
python query_bills.py bills.csv -E -F title~labor -F congress==118

# Health or education bills in the Senate
python query_bills.py bills.csv -E -F title~health -F originChamber==Senate

# Save expanded search results
python query_bills.py bills.csv -E -F title~veterans -o veteran_bills.csv
```

---

### Query Examples

**Search by title keyword:**

```bash
python query_bills.py bills.csv -F title~climate
python query_bills.py bills.csv -F title~"veterans affairs"
```

**Filter by Congress and bill type:**

```bash
python query_bills.py bills.csv -F congress==118 -F billType==HR
```

**Date range filter:**

```bash
python query_bills.py bills.csv -F "introducedDate>=2024-01-01" -F "introducedDate<=2024-12-31"
```

**Filter by chamber and topic:**

```bash
python query_bills.py bills.csv -F originChamber==House -F title~health
```

**Regex search:**

```bash
python query_bills.py bills.csv -F "title=^To amend"
python query_bills.py bills.csv -F "latestActionText=became public law"
```

**Multiple bill types:**

```bash
python query_bills.py bills.csv -F billType=HR,S
```

**Sort by date, limit results:**

```bash
python query_bills.py bills.csv -F congress==118 -s introducedDate -l 50
```

**Reverse sort (newest first):**

```bash
python query_bills.py bills.csv -F billType==HR -s latestActionDate -r -l 25
```

**Show only specific columns:**

```bash
python query_bills.py bills.csv -F title~education -c title,billType,billNumber,introducedDate
```

**Count only:**

```bash
python query_bills.py bills.csv -F billType==HR --count
```

**Save filtered results:**

```bash
python query_bills.py bills.csv -F policyArea~education -o education_bills.csv
python query_bills.py bills.json -F title~veterans -o veterans.json
```

**List available fields:**

```bash
python query_bills.py bills.csv --list-fields
```

**API mode — look up a specific bill:**

```bash
python query_bills.py --api --bill 118/hr/3076 -k YOUR_KEY
```

**API mode — list recent bills with filter:**

```bash
python query_bills.py --api --congress 119 --types hr -F title~climate -l 10 -k YOUR_KEY
```

**API mode — list and save:**

```bash
python query_bills.py --api --congress 118 -l 100 -o recent_bills.csv
```

**Combine API fetch with local filtering (pipeline):**

```bash
# Fetch 500 recent HR bills from API, save locally, then query
python query_bills.py --api --congress 118 --types hr -l 500 -o hr_bills.csv
python query_bills.py hr_bills.csv -F title~tax -c title,billNumber
```

**Expanded search — labor and worker rights:**

```bash
python query_bills.py bills.csv -E -F title~labor
python query_bills.py bills.csv -E -F title~workers
python query_bills.py bills.csv -E -F title~"minimum wage"
# All three match: labor, worker, wage, union, strike, workplace safety,
# family leave, equal pay, gig worker, wage theft, etc.
```

**Expanded search — climate and environment:**

```bash
python query_bills.py bills.csv -E -F title~climate
# Matches: climate, global warming, greenhouse gas, carbon, emission, etc.

python query_bills.py bills.csv -E -F title~environment
# Matches: environment, pollution, conservation, biodiversity, wildlife, etc.
```

**Expanded search — save to file:**

```bash
python query_bills.py bills.csv -E -F title~veterans -o veteran_bills.csv
python query_bills.py bills.csv -E -F title~education -o education_bills.csv
```

---

## Bill Types Reference

| Code | Full Name | Description |
|------|-----------|-------------|
| `hr` | House Bill | Legislation introduced in the House |
| `s` | Senate Bill | Legislation introduced in the Senate |
| `hjres` | House Joint Resolution | Joint resolution from the House |
| `sjres` | Senate Joint Resolution | Joint resolution from the Senate |
| `hconres` | House Concurrent Resolution | Concurrent resolution from the House |
| `sconres` | Senate Concurrent Resolution | Concurrent resolution from the Senate |
| `hres` | House Simple Resolution | Simple resolution from the House |
| `sres` | Senate Simple Resolution | Simple resolution from the Senate |

---

## Troubleshooting

**403 Forbidden:**
- Verify your API key at https://api.congress.gov
- Make sure the key is passed correctly: `--api-key YOUR_KEY`
- Try setting `CONGRESS_API_KEY` as an environment variable instead
- If on a VPN or server, try disconnecting and retrying

**404 Not Found:**
- The API may be temporarily down. Try again in a few minutes.
- The scraper retries automatically up to 5 times with backoff.

**Rate Limited (429):**
- `DEMO_KEY` is limited to 30 requests/hour — get a free key for 5,000/hr
- The scripts wait and retry automatically on rate limits

**Empty results:**
- Check that the congress number is valid (current is `119`)
- Use `--list-fields` to verify field names in your data
- Check filter syntax — operators must be directly attached to the field name (e.g. `title~climate`, not `title ~ climate`)

**Connection errors:**
- The scripts retry automatically up to 5 times with increasing delays
- Check your internet connection
- Try a smaller request first: `python query_bills.py --api --bill 118/hr/1 -k YOUR_KEY`
