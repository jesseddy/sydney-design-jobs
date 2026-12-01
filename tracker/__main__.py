"""Check every company's job feed and record new Sydney design roles.

    python3 -m tracker              # normal run, writes data/
    python3 -m tracker --dry-run    # print what it would record, write nothing
    python3 -m tracker --only canva # check one company (matches name or slug)
    python3 -m tracker --workday    # check only the Workday companies (run from a Mac: Workday's
                                    # bot protection challenges requests from GitHub's servers)
    python3 -m tracker --debug      # also list design titles dropped for location

Each full run also saves today's trend numbers to data/daily.csv and data/daily_companies.csv
(see snapshot.py).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import feeds, filters, snapshot
from .models import Company, Job
from .sources import SOURCES

ROOT = Path(__file__).resolve().parent.parent
COMPANIES = ROOT / "companies.csv"
JOBS_JSON = ROOT / "data" / "jobs.json"
JOBS_CSV = ROOT / "data" / "jobs.csv"
STATUS_JSON = ROOT / "data" / "status.json"
SITE_DATA = ROOT / "site" / "data.js"
CAUTIONS = ROOT / "cautions.csv"  # "Read before applying" notes about a company's hiring, shown on the page

FAIL_AFTER = 3  # fail the run (GitHub emails you) when a feed has failed this many times in a row
CSV_FIELDS = ["first_seen", "company", "title", "location", "posted_at", "url", "closed_at", "seeded", "id"]


def pause_until(company: Company) -> str | None:
    m = re.search(r"paused until (\d{4}-\d{2}-\d{2})", company.notes, re.I)
    return m.group(1) if m else None


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def load_companies(path: Path) -> list[Company]:
    companies = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",", 5)]
        parts += [""] * (6 - len(parts))
        name, type_, url, system, slug, notes = parts
        if system and system not in SOURCES:
            sys.exit(f"companies.csv: unknown system {system!r} for {name}")
        if system and not slug:
            sys.exit(f"companies.csv: {name} has a system but no slug")
        companies.append(Company(name, type_, url, system, slug, notes))
    return companies


def load_cautions(path: Path) -> dict[str, dict]:
    """Company name -> its caution (heading, summary, source), from cautions.csv."""
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {r["company"].strip(): {k: (v or "").strip() for k, v in r.items() if k != "company"}
                for r in csv.DictReader(f) if (r.get("company") or "").strip()}


def write_site_data(path: Path, companies: list[Company], db: dict, status: dict, checked_at: str | None) -> None:
    """Write the data the web page reads. It's a .js file so the page works when opened
    straight from disk (browsers block reading .json files that way)."""
    cautions = load_cautions(CAUTIONS)

    def company_row(c: Company) -> dict:
        st = status.get(c.key, {}) if c.tracked else {}
        return {
            "name": c.name,
            "type": c.type,
            "careers_url": c.careers_url,
            "tracked": c.tracked,
            # From the last successful check. None when not tracked or never checked.
            "sydney_jobs": st.get("sydney_jobs"),
            "sydney_jobs_min": st.get("sydney_jobs_min", False),  # True: some jobs had no location
            "count_unknown": c.tracked and c.key in status and st.get("sydney_jobs") is None,
            "design_jobs": st.get("design_jobs"),
            # Avature sites are only searched for design keywords, so their Sydney total is unknown.
            "search_only": c.system == "avature",
            "caution": cautions.get(c.name),
        }

    companies_out = sorted((company_row(c) for c in companies), key=lambda c: c["name"].lower())
    open_jobs = [j for j in db["jobs"] if not j.get("closed_at")]
    open_jobs.sort(key=lambda j: (j["first_seen"], j.get("posted_at") or ""), reverse=True)
    keep = ("company", "title", "location", "url", "posted_at", "updated_at", "first_seen", "seeded")
    data = {
        "checked_at": checked_at,
        "companies": companies_out,
        "jobs": [{k: j.get(k) for k in keep} for j in open_jobs],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("window.JOBS_DATA = " + json.dumps(data, indent=2, ensure_ascii=False) + ";\n")


def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def write_csv(path: Path, jobs: list[dict]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(jobs)


def record_for(company: Company, job: Job, seen_at: str, seeded: bool) -> dict:
    return {
        "id": f"{company.key}:{job.id}",
        "company": company.name,
        "title": job.title,
        "location": "; ".join(job.locations),
        "url": job.url,
        "posted_at": job.posted_at,
        "updated_at": job.updated_at,
        "first_seen": seen_at,
        "closed_at": None,
        # True when the role was already up the first time we checked this company,
        # so first_seen is not when it went live. Leave these out of timing analysis.
        "seeded": seeded,
        "system": company.system,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--workday", action="store_true", help="check only the companies on Workday")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--site-only", action="store_true", help="rebuild site/data.js without checking feeds")
    args = ap.parse_args()

    all_companies = load_companies(COMPANIES)
    if args.site_only:
        db = load_json(JOBS_JSON, {"companies": {}, "jobs": []})
        # Keep the last real check time shown on the page (no feeds are checked here).
        prev = SITE_DATA.read_text() if SITE_DATA.exists() else ""
        m = re.search(r'"checked_at":\s*"([^"]+)"', prev)
        write_site_data(SITE_DATA, all_companies, db, load_json(STATUS_JSON, {}), m.group(1) if m else None)
        feeds.write_feeds(SITE_DATA.parent, db, m.group(1) if m else None)
        print(f"Wrote {SITE_DATA.relative_to(ROOT)}, new.json and feed.xml")
        return 0

    companies = [c for c in all_companies if c.tracked]
    # "paused until YYYY-MM-DD" in a company's notes skips it until that date (e.g. while a job
    # system is rate-limiting us). Paused companies keep their saved roles; nothing is closed.
    today = datetime.now(timezone.utc).date().isoformat()
    paused = [c for c in companies if (pause_until(c) or "") > today]
    for c in paused:
        print(f"pause {c.name:<28} until {pause_until(c)}")
    # SKIP_SYSTEMS (e.g. "workday", set in the GitHub workflow): job systems this machine doesn't
    # check, treated like paused companies: saved roles kept, nothing closed, not counted as
    # failing. Workday's bot protection challenges GitHub's servers, so a Mac checks it instead
    # (python3 -m tracker --workday). Ignored when --workday asks for those companies directly.
    skip_systems = {x.strip() for x in os.environ.get("SKIP_SYSTEMS", "").lower().split(",") if x.strip()}
    if args.workday:
        skip_systems.discard("workday")
    skipped = [c for c in companies if c.system in skip_systems and c not in paused]
    if skipped:
        print(f"skip  {len(skipped)} {', '.join(sorted(skip_systems))} companies (checked from a Mac instead)")
    paused += skipped
    companies = [c for c in companies if c not in paused]
    if args.only:
        q = args.only.lower()
        companies = [c for c in companies if q in c.name.lower() or q in c.slug.lower()]
    if args.workday:
        companies = [c for c in companies if c.system == "workday"]

    db = load_json(JOBS_JSON, {"companies": {}, "jobs": []})
    status = load_json(STATUS_JSON, {})
    by_id = {j["id"]: j for j in db["jobs"]}
    seen_at = now_utc()

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {c.key: pool.submit(SOURCES[c.system], c.slug) for c in companies}

    new_count = 0
    for c in companies:
        st = status.setdefault(c.key, {"name": c.name, "consecutive_failures": 0, "last_error": None})
        st["name"] = c.name
        try:
            feed = futures[c.key].result()
        except Exception as e:  # one broken feed must not stop the others
            st["consecutive_failures"] += 1
            st["last_error"] = f"{type(e).__name__}: {e}"[:300]
            print(f"FAIL  {c.name:<28} {st['last_error']}")
            continue
        st["consecutive_failures"] = 0
        st["last_error"] = None

        seeding = c.key not in db["companies"]
        # "remote across Australia" in the company's notes: its Australian roles are open to
        # remote work from anywhere in Australia, so they count (and show as "<city> / Remote").
        if c.remote_au:
            for j in feed:
                if filters.in_australia(j) and "Remote, Australia" not in j.locations:
                    j.locations.append("Remote, Australia")
        matched = [j for j in feed if filters.matches(j)]
        # Sydney job count for the companies list. Jobs with no usable location can't be
        # counted: if that's most of them the count is unknown, otherwise it's a minimum.
        unknown = sum(1 for j in feed if filters.location_unknown(j))
        st["sydney_jobs"] = (
            None if feed and unknown > len(feed) / 2
            else sum(1 for j in feed if filters.is_sydney_or_remote_au(j))
        )
        st["sydney_jobs_min"] = bool(unknown) and st["sydney_jobs"] is not None
        st["design_jobs"] = len(matched)
        matched_ids = set()
        for job in matched:
            rid = f"{c.key}:{job.id}"
            matched_ids.add(rid)
            rec = by_id.get(rid)
            if rec is None:
                rec = record_for(c, job, seen_at, seeding)
                by_id[rid] = rec
                db["jobs"].append(rec)
                new_count += 1
                tag = "seed" if seeding else "NEW "
                print(f"{tag}  {c.name:<28} {job.title}  [{rec['location']}]")
            else:
                rec["closed_at"] = None  # back up again after being taken down
                rec["title"], rec["url"] = job.title, job.url
                rec["location"] = "; ".join(job.locations)
                rec["updated_at"] = job.updated_at

        # Roles no longer in the feed are closed. Skip if the feed came back empty,
        # which is more often an API hiccup than every job closing at once.
        if feed:
            for rec in db["jobs"]:
                if rec["id"].startswith(c.key + ":") and rec["closed_at"] is None and rec["id"] not in matched_ids:
                    rec["closed_at"] = seen_at
                    print(f"gone  {c.name:<28} {rec['title']}")

        if seeding:
            db["companies"][c.key] = {"name": c.name, "first_checked": seen_at}

        print(f"ok    {c.name:<28} {len(feed):>4} jobs in feed, {len(matched)} Sydney design")
        if args.debug:
            for j in feed:
                if filters.is_design_title(j.title) and not filters.is_sydney_or_remote_au(j):
                    print(f"        (not Sydney) {j.title}  [{'; '.join(j.locations)}] country={j.country!r}")

    db["jobs"].sort(key=lambda r: (r["first_seen"], r["company"], r["title"]), reverse=True)
    print(f"\n{new_count} new role(s) recorded; {sum(1 for j in db['jobs'] if not j['closed_at'])} open in total.")

    if not args.dry_run:
        write_json(JOBS_JSON, db)
        write_csv(JOBS_CSV, db["jobs"])
        write_json(STATUS_JSON, dict(sorted(status.items())))
        write_site_data(SITE_DATA, all_companies, db, status, seen_at)
        feeds.write_feeds(SITE_DATA.parent, db, seen_at)  # site/new.json and site/feed.xml

    paused_keys = {c.key for c in paused}
    # Daily trends: overwrite today's rows. Skipped for --only runs, which check one company.
    if not args.dry_run and not args.only and not args.workday:
        snapshot.record(all_companies, db, status, paused_keys, seen_at)

    # Paused companies keep their old failure count, so leave them out (they aren't being checked).
    broken = [s["name"] for k, s in status.items()
              if k not in paused_keys and s["consecutive_failures"] >= FAIL_AFTER]
    if broken:
        print(f"\nFeeds failing {FAIL_AFTER}+ runs in a row: {', '.join(broken)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
