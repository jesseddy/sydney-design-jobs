"""Daily snapshot for trends over time.

Every run overwrites today's rows (Sydney date), so the last check of the day is the one that
stays. Days the Mac was off are simply missing.

    data/daily.csv            one row per day: totals for the whole board
    data/daily_companies.csv  one row per company per day: all Sydney roles and open design roles

Role numbers (open, new, closed) can be rebuilt for any past day from jobs.json, so
`python3 -m tracker.snapshot --backfill` fills in days before the snapshot existed. Company job
counts can't be rebuilt, because each run overwrites them; that's what daily_companies.csv keeps.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

SYDNEY = ZoneInfo("Australia/Sydney")
ROOT = Path(__file__).resolve().parent.parent
DAILY = ROOT / "data" / "daily.csv"
DAILY_COMPANIES = ROOT / "data" / "daily_companies.csv"

DAILY_FIELDS = [
    "date", "checked_at", "source",
    # Design roles only (what the board lists)
    "open_design_roles", "open_design_lead", "open_design_staff", "open_design_senior", "open_design_designer",
    "new_design_roles", "closed_design_roles", "companies_hiring_designers", "median_days_design_open",
    # All roles in Sydney, of every kind, at the companies we track (live runs only; blank on
    # backfilled days). design_share_of_sydney_pct only counts companies whose total is known.
    "all_sydney_roles", "companies_with_sydney_count", "design_share_of_sydney_pct",
    # The hypothesis: days from a design role's own posted date to when we first saw it
    "median_days_to_first_seen",
    # Context for reading trends
    "companies_tracked", "companies_paused", "companies_failing",
]
COMPANY_FIELDS = ["date", "company", "status", "all_sydney_roles", "all_sydney_roles_is_minimum", "open_design_roles"]

# Same levels as the page's chips (site/index.html, LEVELS). First match wins.
LEVELS = [
    ("lead", re.compile(r"\b(lead|head|director|manager|principal|vp|vice president)\b", re.I)),
    ("staff", re.compile(r"\bstaff\b", re.I)),
    ("senior", re.compile(r"\b(senior|sr\.?|snr)\b", re.I)),
]


def level_of(title: str) -> str:
    return next((name for name, rx in LEVELS if rx.search(title)), "designer")


def parse_ts(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def sydney_day(ts: datetime) -> date:
    return ts.astimezone(SYDNEY).date()


def role_numbers(jobs: list[dict], day: date) -> dict:
    """Role counts as at the end of a Sydney day, worked out from jobs.json alone."""
    end = datetime.combine(day + timedelta(days=1), time(), SYDNEY)

    def open_at_end(j):
        first, closed = parse_ts(j["first_seen"]), parse_ts(j.get("closed_at"))
        return first < end and (closed is None or closed >= end)

    open_jobs = [j for j in jobs if open_at_end(j)]
    # "New" leaves out roles that were already up the first time we checked a company.
    new = [j for j in jobs if not j.get("seeded") and sydney_day(parse_ts(j["first_seen"])) == day]
    closed = [j for j in jobs if j.get("closed_at") and sydney_day(parse_ts(j["closed_at"])) == day]

    levels = {name: 0 for name in ("lead", "staff", "senior", "designer")}
    for j in open_jobs:
        levels[level_of(j["title"])] += 1

    # Age uses the role's own posted date when there is one, otherwise when we first saw it.
    ages = []
    for j in open_jobs:
        start = date.fromisoformat(j["posted_at"][:10]) if j.get("posted_at") else sydney_day(parse_ts(j["first_seen"]))
        ages.append((day - start).days)

    lags = [
        (sydney_day(parse_ts(j["first_seen"])) - date.fromisoformat(j["posted_at"][:10])).days
        for j in new if j.get("posted_at")
    ]
    return {
        "open_design_roles": len(open_jobs),
        "open_design_lead": levels["lead"],
        "open_design_staff": levels["staff"],
        "open_design_senior": levels["senior"],
        "open_design_designer": levels["designer"],
        "new_design_roles": len(new),
        "closed_design_roles": len(closed),
        "companies_hiring_designers": len({j["company"] for j in open_jobs}),
        "median_days_design_open": median(ages) if ages else "",
        "median_days_to_first_seen": median(lags) if lags else "",
    }


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write_rows(path: Path, fields: list[str], rows: list[dict]) -> None:
    rows.sort(key=lambda r: (r["date"], r.get("company", "").lower()))
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def replace_day(path: Path, fields: list[str], day: str, new_rows: list[dict]) -> None:
    rows = [r for r in read_rows(path) if r["date"] != day] + new_rows
    write_rows(path, fields, rows)


def record(companies, db: dict, status: dict, paused_keys: set[str], checked_at: str) -> None:
    """Save today's snapshot. Called at the end of every full tracker run."""
    day = sydney_day(parse_ts(checked_at))
    tracked = [c for c in companies if c.tracked]

    company_rows = []
    for c in tracked:
        state = ("paused" if c.key in paused_keys
                 else "failed" if status.get(c.key, {}).get("consecutive_failures") else "ok")
        # Counts only come from a check that worked today; paused or failed companies are left blank
        # rather than repeating old numbers.
        st = status.get(c.key, {}) if state == "ok" else {}
        company_rows.append({
            "date": day.isoformat(),
            "company": c.name,
            "status": state,
            "all_sydney_roles": "" if st.get("sydney_jobs") is None else st["sydney_jobs"],
            "all_sydney_roles_is_minimum": "yes" if st.get("sydney_jobs_min") else "",
            "open_design_roles": "" if st.get("design_jobs") is None else st["design_jobs"],
        })

    # Design share only counts companies whose Sydney total is known, so unknowns don't skew it.
    known = [r for r in company_rows if r["all_sydney_roles"] != "" and r["open_design_roles"] != ""]
    total = sum(r["all_sydney_roles"] for r in known)
    design = sum(r["open_design_roles"] for r in known)

    row = {
        "date": day.isoformat(),
        "checked_at": checked_at,
        "source": "live",
        **role_numbers(db["jobs"], day),
        "all_sydney_roles": total if known else "",
        "companies_with_sydney_count": len(known),
        "design_share_of_sydney_pct": round(100 * design / total, 2) if total else "",
        "companies_tracked": len(tracked),
        "companies_paused": sum(r["status"] == "paused" for r in company_rows),
        "companies_failing": sum(r["status"] == "failed" for r in company_rows),
    }
    replace_day(DAILY, DAILY_FIELDS, day.isoformat(), [row])
    replace_day(DAILY_COMPANIES, COMPANY_FIELDS, day.isoformat(), company_rows)


def backfill(jobs_path: Path) -> list[str]:
    """Rebuild role numbers for past days without a live row. Never overwrites a live row."""
    db = json.loads(jobs_path.read_text())
    starts = [parse_ts(c["first_checked"]) for c in db["companies"].values()]
    if not starts:
        return []
    today = datetime.now(SYDNEY).date()
    rows = [r for r in read_rows(DAILY) if r["source"] != "backfilled"]
    live = {r["date"] for r in rows}
    added = []
    day = min(sydney_day(s) for s in starts)
    while day < today:
        if day.isoformat() not in live:
            # Companies we had started checking by the end of that day, so jumps from adding
            # companies can be told apart from jumps in hiring.
            end = datetime.combine(day + timedelta(days=1), time(), SYDNEY)
            rows.append({
                "date": day.isoformat(), "source": "backfilled",
                **role_numbers(db["jobs"], day),
                "companies_tracked": sum(s < end for s in starts),
            })
            added.append(day.isoformat())
        day += timedelta(days=1)
    write_rows(DAILY, DAILY_FIELDS, rows)
    return added


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--backfill", action="store_true", help="add role numbers for past days from jobs.json")
    args = ap.parse_args()
    if args.backfill:
        added = backfill(ROOT / "data" / "jobs.json")
        print(f"Added {len(added)} day(s): {', '.join(added) or 'none'}")
    else:
        ap.print_help()
