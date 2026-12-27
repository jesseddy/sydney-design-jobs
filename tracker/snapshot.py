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

from .cities import City, default_city, load_cities

SYDNEY = ZoneInfo("Australia/Sydney")
ROOT = Path(__file__).resolve().parent.parent
DAILY = ROOT / "data" / "daily.csv"
DAILY_COMPANIES = ROOT / "data" / "daily_companies.csv"


def fields_for(prefix: str) -> tuple[list[str], list[str]]:
    daily_fields = [
        "date", "checked_at", "source",
        # Design roles only (what the board lists)
        "open_design_roles", "open_design_lead", "open_design_staff", "open_design_senior", "open_design_designer",
        "new_design_roles", "closed_design_roles", "companies_hiring_designers", "median_days_design_open",
        # All roles in the city, of every kind, at the companies we track (live runs only).
        f"all_{prefix}_roles", f"companies_with_{prefix}_count", f"design_share_of_{prefix}_pct",
        # The hypothesis: days from a design role's own posted date to when we first saw it
        "median_days_to_first_seen",
        # Context for reading trends
        "companies_tracked", "companies_paused", "companies_failing",
    ]
    company_fields = [
        "date", "company", "status",
        f"all_{prefix}_roles", f"all_{prefix}_roles_is_minimum", "open_design_roles",
    ]
    return daily_fields, company_fields


DAILY_FIELDS, COMPANY_FIELDS = fields_for("sydney")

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


def local_day(ts: datetime, tz: ZoneInfo = SYDNEY) -> date:
    return ts.astimezone(tz).date()


def sydney_day(ts: datetime) -> date:
    return local_day(ts, SYDNEY)


def role_numbers(jobs: list[dict], day: date, tz: ZoneInfo = SYDNEY) -> dict:
    """Role counts as at the end of a local day, worked out from jobs.json alone."""
    end = datetime.combine(day + timedelta(days=1), time(), tz)

    def open_at_end(j):
        first, closed = parse_ts(j["first_seen"]), parse_ts(j.get("closed_at"))
        return first < end and (closed is None or closed >= end)

    open_jobs = [j for j in jobs if open_at_end(j)]
    # "New" leaves out roles that were already up the first time we checked a company.
    new = [j for j in jobs if not j.get("seeded") and local_day(parse_ts(j["first_seen"]), tz) == day]
    closed = [j for j in jobs if j.get("closed_at") and local_day(parse_ts(j["closed_at"]), tz) == day]

    levels = {name: 0 for name in ("lead", "staff", "senior", "designer")}
    for j in open_jobs:
        levels[level_of(j["title"])] += 1

    # Age uses the role's own posted date when there is one, otherwise when we first saw it.
    ages = []
    for j in open_jobs:
        start = date.fromisoformat(j["posted_at"][:10]) if j.get("posted_at") else local_day(parse_ts(j["first_seen"]), tz)
        ages.append((day - start).days)

    lags = [
        (local_day(parse_ts(j["first_seen"]), tz) - date.fromisoformat(j["posted_at"][:10])).days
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
    path.parent.mkdir(parents=True, exist_ok=True)
    rows.sort(key=lambda r: (r["date"], r.get("company", "").lower()))
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def replace_day(path: Path, fields: list[str], day: str, new_rows: list[dict]) -> None:
    rows = [r for r in read_rows(path) if r["date"] != day] + new_rows
    write_rows(path, fields, rows)


def record(
    companies,
    db: dict,
    status: dict,
    paused_keys: set[str],
    checked_at: str,
    *,
    skipped_keys: set[str] | None = None,
    city: City | None = None,
) -> None:
    """Save today's snapshot. Called at the end of every full tracker run."""
    active_city = city or default_city()
    tz = ZoneInfo(active_city.timezone)
    prefix = active_city.count_field_prefix
    daily_fields, company_fields = fields_for(prefix)
    daily_path = active_city.daily_csv if city is not None else DAILY
    daily_companies_path = active_city.daily_companies_csv if city is not None else DAILY_COMPANIES

    all_col = f"all_{prefix}_roles"
    min_col = f"all_{prefix}_roles_is_minimum"
    count_col = f"companies_with_{prefix}_count"
    share_col = f"design_share_of_{prefix}_pct"

    day = local_day(parse_ts(checked_at), tz)
    day_str = day.isoformat()
    skipped_keys = skipped_keys or set()
    tracked = [c for c in companies if c.tracked and c.applies_to(active_city)]

    # If some systems were skipped on this host (SKIP_SYSTEMS), preserve any "ok" rows already
    # recorded today by another host so a fallback run doesn't wipe out their daily counts.
    prev_today = {
        r["company"]: r
        for r in read_rows(daily_companies_path)
        if r.get("date") == day_str and r.get("status") == "ok"
    }

    company_rows = []
    for c in tracked:
        if c.key in skipped_keys and c.name in prev_today:
            prev = prev_today[c.name]
            company_rows.append({
                "date": day_str,
                "company": c.name,
                "status": "ok",
                all_col: int(prev[all_col]) if prev.get(all_col, "") != "" else "",
                min_col: prev.get(min_col, ""),
                "open_design_roles": int(prev["open_design_roles"]) if prev.get("open_design_roles", "") != "" else "",
            })
            continue
        state = ("paused" if (c.key in paused_keys or c.key in skipped_keys)
                 else "failed" if status.get(c.key, {}).get("consecutive_failures") else "ok")
        # Counts only come from a check that worked today; paused or failed companies are left blank
        # rather than repeating old numbers.
        st = status.get(c.key, {}) if state == "ok" else {}
        city_jobs = st.get("city_jobs") if "city_jobs" in st else st.get("sydney_jobs")
        city_jobs_min = st.get("city_jobs_min") if "city_jobs_min" in st else st.get("sydney_jobs_min")
        company_rows.append({
            "date": day_str,
            "company": c.name,
            "status": state,
            all_col: "" if city_jobs is None else city_jobs,
            min_col: "yes" if city_jobs_min else "",
            "open_design_roles": "" if st.get("design_jobs") is None else st["design_jobs"],
        })

    # Design share only counts companies whose city total is known, so unknowns don't skew it, and
    # leaves out companies marked "leave out of share" (their own rows keep the real counts).
    left_out = {c.name for c in tracked if c.left_out_of_share}
    known = [r for r in company_rows
             if r[all_col] != "" and r["open_design_roles"] != "" and r["company"] not in left_out]
    total = sum(r[all_col] for r in known)
    design = sum(r["open_design_roles"] for r in known)

    row = {
        "date": day_str,
        "checked_at": checked_at,
        "source": "live",
        **role_numbers(db["jobs"], day, tz),
        all_col: total if known else "",
        count_col: len(known),
        share_col: round(100 * design / total, 2) if total else "",
        "companies_tracked": len(tracked),
        "companies_paused": sum(r["status"] == "paused" for r in company_rows),
        "companies_failing": sum(r["status"] == "failed" for r in company_rows),
    }
    replace_day(daily_path, daily_fields, day_str, [row])
    replace_day(daily_companies_path, company_fields, day_str, company_rows)
    if city is not None:  # tracker runs always pass the city; tests that patch DAILY don't
        write_site_trends(active_city, companies, daily_path)


# What the trends page (site/trends.html) charts, from daily.csv. Written into the site folder on
# every full run, since the site can't read data/.
TREND_FIELDS = [
    "open_design_roles", "open_design_lead", "open_design_staff", "open_design_senior", "open_design_designer",
    "new_design_roles", "closed_design_roles", "companies_hiring_designers", "median_days_design_open",
    "median_days_to_first_seen", "companies_tracked", "companies_failing",
]


def _number(value: str):
    if value in ("", None):
        return None
    n = float(value)
    return int(n) if n.is_integer() else n


def write_site_trends(city: City, companies, daily_path: Path | None = None) -> Path:
    daily_path = daily_path or city.daily_csv
    prefix = city.count_field_prefix
    fields = TREND_FIELDS + [f"all_{prefix}_roles", f"design_share_of_{prefix}_pct"]
    days = []
    for r in read_rows(daily_path):
        day = {"date": r["date"], "backfilled": r.get("source") == "backfilled"}
        for f in fields:
            key = f.replace(f"_{prefix}", "_city")  # same keys for every city
            day[key] = _number(r.get(f, ""))
        days.append(day)
    out = city.site_dir / "trends.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    left_out = sorted(c.name for c in companies if c.tracked and c.applies_to(city) and c.left_out_of_share)
    out.write_text(json.dumps({"city": city.name, "left_out_of_share": left_out, "days": days},
                              indent=1, ensure_ascii=False) + "\n")
    return out


def backfill(jobs_path: Path, *, city: City | None = None) -> list[str]:
    """Rebuild role numbers for past days without a live row. Never overwrites a live row."""
    active_city = city or default_city()
    tz = ZoneInfo(active_city.timezone)
    daily_fields, _ = fields_for(active_city.count_field_prefix)
    daily_path = active_city.daily_csv if city is not None else DAILY

    db = json.loads(jobs_path.read_text())
    starts = [parse_ts(c["first_checked"]) for c in db["companies"].values()]
    if not starts:
        return []
    today = datetime.now(tz).date()
    rows = [r for r in read_rows(daily_path) if r["source"] != "backfilled"]
    live = {r["date"] for r in rows}
    added = []
    day = min(local_day(s, tz) for s in starts)
    while day < today:
        if day.isoformat() not in live:
            # Companies we had started checking by the end of that day, so jumps from adding
            # companies can be told apart from jumps in hiring.
            end = datetime.combine(day + timedelta(days=1), time(), tz)
            rows.append({
                "date": day.isoformat(), "source": "backfilled",
                **role_numbers(db["jobs"], day, tz),
                "companies_tracked": sum(s < end for s in starts),
            })
            added.append(day.isoformat())
        day += timedelta(days=1)
    write_rows(daily_path, daily_fields, rows)
    return added


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--backfill", action="store_true", help="add role numbers for past days from jobs.json")
    ap.add_argument("--city", help="city id from cities.json (default: default city)")
    args = ap.parse_args()
    if args.backfill:
        cities, default_id = load_cities()
        target_id = (args.city or default_id).lower()
        target = next((c for c in cities if c.id == target_id), None)
        if target is None:
            raise SystemExit(f"Unknown city: {target_id!r}")
        added = backfill(target.jobs_json, city=target)
        print(f"Added {len(added)} day(s) for {target.name}: {', '.join(added) or 'none'}")
    else:
        ap.print_help()
