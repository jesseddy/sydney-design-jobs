"""Check every company's job feed once and record design roles for each configured city.

    python3 -m tracker                  # normal run for all cities in cities.json
    python3 -m tracker --city sydney    # filter/write one city only
    python3 -m tracker --dry-run        # print what it would record, write nothing
    python3 -m tracker --only canva     # check one company (matches name or slug)
    python3 -m tracker --workday        # check only the Workday companies
    python3 -m tracker --debug          # also list design titles dropped for location
    python3 -m tracker --site-only      # rebuild site data/feeds without checking feeds

Each full run also saves today's trend numbers to daily.csv and daily_companies.csv
(see snapshot.py).
"""
from __future__ import annotations

import argparse
import csv
import inspect
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import feeds, filters, sitegen, snapshot
from .cities import City, default_city, load_cities
from .models import Company, Job
from .sources import SOURCES

ROOT = Path(__file__).resolve().parent.parent
COMPANIES = ROOT / "companies.csv"
# Each city's data and page files are under its data_dir / site_dir (see cities.json).
CAUTIONS = ROOT / "cautions.csv"  # "Read before applying" notes about a company's hiring, shown on the page

FAIL_AFTER = 3  # fail the run (GitHub emails you) when a feed has failed this many times in a row
EMPTY_CLOSE_AFTER = 2  # close roles after this many consecutive empty feeds (avoids 1-off API hiccups, still closes 1->0)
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


def write_site_data(
    path: Path,
    companies: list[Company],
    db: dict,
    status: dict,
    checked_at: str | None,
    *,
    city: City | None = None,
) -> None:
    """Write the data the web page reads. It's a .js file so the page works when opened
    straight from disk (browsers block reading .json files that way)."""
    active_city = city or default_city()
    cautions = load_cautions(CAUTIONS)
    city_companies = [c for c in companies if c.applies_to(active_city)]

    def company_row(c: Company) -> dict:
        st = status.get(c.key, {}) if c.tracked else {}
        city_jobs = st.get("city_jobs") if "city_jobs" in st else st.get("sydney_jobs")
        city_jobs_min = st.get("city_jobs_min") if "city_jobs_min" in st else st.get("sydney_jobs_min", False)
        row = {
            "name": c.name,
            "type": c.type,
            "careers_url": c.careers_url,
            "tracked": c.tracked,
            # From the last successful check. None when not tracked or never checked.
            "city_jobs": city_jobs,
            "city_jobs_min": bool(city_jobs_min),  # True: some jobs had no location
            "count_unknown": c.tracked and c.key in status and city_jobs is None,
            "design_jobs": st.get("design_jobs"),
            # Avature sites are only searched for design keywords, so their city total is unknown.
            "search_only": c.system == "avature",
            "caution": cautions.get(c.name),
        }
        if active_city.count_field_prefix == "sydney":
            row["sydney_jobs"] = city_jobs
            row["sydney_jobs_min"] = bool(city_jobs_min)
        return row

    companies_out = sorted((company_row(c) for c in city_companies), key=lambda c: c["name"].lower())
    open_jobs = [j for j in db["jobs"] if not j.get("closed_at")]
    open_jobs.sort(key=lambda j: (j["first_seen"], j.get("posted_at") or ""), reverse=True)
    keep = ("company", "title", "location", "url", "posted_at", "updated_at", "first_seen", "seeded")
    data = {
        "checked_at": checked_at,
        "city": active_city.to_frontend_dict(feeds.site_url_for(active_city)),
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(jobs)


# On a company's first check, a role the company says it posted this recently still counts as
# new: it went up just before we started watching, so it isn't a months-old role.
JUST_POSTED_DAYS = 2


def just_posted(job: Job, seen_at: str) -> bool:
    if not job.posted_at:
        return False
    since = (datetime.fromisoformat(seen_at.replace("Z", "+00:00")) - timedelta(days=JUST_POSTED_DAYS)).date()
    return job.posted_at[:10] >= since.isoformat()


# A role taken down and put back up within this long, with the same title and location, is the same
# role relisted under a new id (Resonate does this every few days), not a new one.
RELIST_DAYS = 14


def relisted_from(db: dict, company: Company, job: Job, live_ids: set[str], seen_at: str) -> dict | None:
    """The saved role this listing replaces, or None. Roles still in the feed never count, so two
    openings with the same title stay separate."""
    since = datetime.fromisoformat(seen_at.replace("Z", "+00:00")) - timedelta(days=RELIST_DAYS)
    title, location = job.title.strip().lower(), "; ".join(job.locations)
    found = [
        r for r in db["jobs"]
        if r["id"].startswith(company.key + ":") and r["id"] not in live_ids
        and r["title"].strip().lower() == title and r["location"] == location
        and (r["closed_at"] is None or datetime.fromisoformat(r["closed_at"].replace("Z", "+00:00")) >= since)
    ]
    return max(found, key=lambda r: r["closed_at"] or seen_at, default=None)


def record_for(company: Company, job: Job, seen_at: str, seeded: bool) -> dict:
    rec = {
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
    if job.remote:
        rec["remote"] = True
    return rec


def _fetch_company(company: Company, known: dict[str, dict], cities: list[City]) -> list[Job]:
    fn = SOURCES[company.system]
    params = inspect.signature(fn).parameters
    kwargs = {}
    if "known" in params:
        kwargs["known"] = known
    if "cities" in params:
        kwargs["cities"] = [c for c in cities if company.applies_to(c)]
    return fn(company.slug, **kwargs)


def _known_map(dbs: list[dict]) -> dict[str, dict[str, dict]]:
    """Merge saved open job records across cities, keyed by company_key -> job_id -> record."""
    known_by_company: dict[str, dict[str, dict]] = {}
    for db in dbs:
        for rec in db.get("jobs", []):
            parts = rec["id"].split(":", 2)
            if len(parts) == 3:
                comp_key, job_id = f"{parts[0]}:{parts[1]}", parts[2]
                # Prefer open records if a job appears across multiple city databases.
                existing = known_by_company.setdefault(comp_key, {}).get(job_id)
                if existing is None or (existing.get("closed_at") and not rec.get("closed_at")):
                    known_by_company[comp_key][job_id] = rec
    return known_by_company


def apply_feeds_for_city(
    city: City,
    all_companies: list[Company],
    checked_companies: list[Company],
    fetched: dict[str, list[Job]],
    errors: dict[str, str],
    db: dict,
    status: dict,
    seen_at: str,
    *,
    paused_keys: set[str],
    skipped_keys: set[str],
    dry_run: bool = False,
    debug: bool = False,
    partial: bool = False,
) -> list[str]:
    """Filter fetched raw feeds for one city, update its db/status/site/snapshot, and return
    any broken company names (failing FAIL_AFTER+ runs in a row)."""
    by_id = {j["id"]: j for j in db["jobs"]}
    city_checked = [c for c in checked_companies if c.applies_to(city)]
    new_count = 0
    prefix = f"[{city.id}] " if city.id != default_city().id else ""

    for c in city_checked:
        st = status.setdefault(c.key, {"name": c.name, "consecutive_failures": 0, "last_error": None})
        st["name"] = c.name
        if c.key in errors:
            st["consecutive_failures"] += 1
            st["last_error"] = errors[c.key]
            continue
        st["consecutive_failures"] = 0
        st["last_error"] = None

        raw_feed = fetched[c.key]
        # Avoid mutating the shared Job objects across cities when adding a remote label.
        if c.remote_in(city):
            feed = [
                replace(j, locations=[*j.locations, city.remote_label])
                if filters.in_country(j, city) and city.remote_label not in j.locations
                else j
                for j in raw_feed
            ]
        else:
            feed = raw_feed

        seeding = c.key not in db["companies"]
        matched = [j for j in feed if filters.matches(j, city)]
        unknown = sum(1 for j in feed if filters.location_unknown(j))
        city_jobs = (
            None if feed and unknown > len(feed) / 2
            else sum(1 for j in feed if filters.in_city_or_remote(j, city))
        )
        city_jobs_min = bool(unknown) and city_jobs is not None
        st["city_jobs"] = city_jobs
        st["city_jobs_min"] = city_jobs_min
        if city.count_field_prefix == "sydney":
            st["sydney_jobs"] = city_jobs
            st["sydney_jobs_min"] = city_jobs_min
        st["design_jobs"] = len(matched)

        matched_ids = {f"{c.key}:{job.id}" for job in matched}
        for job in matched:
            rid = f"{c.key}:{job.id}"
            rec = by_id.get(rid)
            if rec is None and (rec := relisted_from(db, c, job, matched_ids, seen_at)):
                # Keep its dates; first_id keeps feed readers from showing it again.
                rec.setdefault("first_id", rec["id"])
                del by_id[rec["id"]]
                rec["id"] = rid
                by_id[rid] = rec
                print(f"{prefix}again {c.name:<28} {job.title}  [{rec['location']}]", flush=True)
            if rec is None:
                rec = record_for(c, job, seen_at, seeding and not just_posted(job, seen_at))
                by_id[rid] = rec
                db["jobs"].append(rec)
                new_count += 1
                tag = "seed" if rec["seeded"] else "NEW "
                print(f"{prefix}{tag}  {c.name:<28} {job.title}  [{rec['location']}]", flush=True)
            else:
                rec["closed_at"] = None  # back up again after being taken down
                rec["title"], rec["url"] = job.title, job.url
                rec["location"] = "; ".join(job.locations)
                rec["updated_at"] = job.updated_at
                if job.remote:
                    rec["remote"] = True
                elif "remote" in rec:
                    del rec["remote"]

        # Roles no longer in the feed are closed. A single empty feed is often an API hiccup,
        # so wait for EMPTY_CLOSE_AFTER consecutive empty runs before closing the last open roles.
        if feed:
            st.pop("consecutive_empty", None)
            should_close = True
        else:
            st["consecutive_empty"] = st.get("consecutive_empty", 0) + 1
            should_close = st["consecutive_empty"] >= EMPTY_CLOSE_AFTER

        if should_close:
            for rec in db["jobs"]:
                if rec["id"].startswith(c.key + ":") and rec["closed_at"] is None and rec["id"] not in matched_ids:
                    rec["closed_at"] = seen_at
                    print(f"{prefix}gone  {c.name:<28} {rec['title']}", flush=True)

        if seeding:
            db["companies"][c.key] = {"name": c.name, "first_checked": seen_at}

        print(f"{prefix}ok    {c.name:<28} {len(feed):>4} jobs in feed, {len(matched)} {city.name} design", flush=True)
        if debug:
            for j in feed:
                if filters.is_design_title(j.title) and not filters.in_city_or_remote(j, city):
                    print(f"{prefix}        (not {city.name}) {j.title}  [{'; '.join(j.locations)}] country={j.country!r}", flush=True)

    db["jobs"].sort(key=lambda r: (r["first_seen"], r["company"], r["title"]), reverse=True)
    open_total = sum(1 for j in db["jobs"] if not j["closed_at"])
    print(f"\n{prefix}{city.name}: {new_count} new role(s) recorded; {open_total} open in total.", flush=True)

    if not dry_run:
        write_json(city.jobs_json, db)
        write_csv(city.jobs_csv, db["jobs"])
        write_json(city.status_json, dict(sorted(status.items())))
        write_site_data(city.site_data_js, all_companies, db, status, seen_at, city=city)
        feeds.write_feeds(city.site_dir, db, seen_at, city=city)
        sitegen.ensure_city_site(city)
        if not partial:
            snapshot.record(all_companies, db, status, paused_keys, seen_at, skipped_keys=skipped_keys, city=city)

    not_checked = paused_keys | skipped_keys
    checked_keys = {c.key for c in city_checked}
    scope = checked_keys if partial else (set(status) - not_checked)
    return [s["name"] for k, s in status.items()
            if k in scope and s["consecutive_failures"] >= FAIL_AFTER]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", help="only run/output one city id from cities.json (default: all cities)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--workday", action="store_true", help="check only the companies on Workday")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--site-only", action="store_true", help="rebuild site data/feeds without checking feeds")
    args = ap.parse_args()

    all_cities, _ = load_cities()
    if args.city:
        wanted = args.city.strip().lower()
        active_cities = [c for c in all_cities if c.id == wanted]
        if not active_cities:
            sys.exit(f"cities.json: unknown city {args.city!r} (available: {', '.join(c.id for c in all_cities)})")
    else:
        active_cities = all_cities

    all_companies = load_companies(COMPANIES)
    if args.site_only:
        if args.dry_run:
            print(f"--dry-run: would rebuild site data for {', '.join(c.id for c in active_cities)}; nothing written")
            return 0
        for city in active_cities:
            db = load_json(city.jobs_json, {"companies": {}, "jobs": []})
            status = load_json(city.status_json, {})
            # Keep the last real check time shown on the page (no feeds are checked here).
            prev = city.site_data_js.read_text() if city.site_data_js.exists() else ""
            m = re.search(r'"checked_at":\s*"([^"]+)"', prev)
            checked_at = m.group(1) if m else None
            write_site_data(city.site_data_js, all_companies, db, status, checked_at, city=city)
            feeds.write_feeds(city.site_dir, db, checked_at, city=city)
            rendered = sitegen.ensure_city_site(city)
            if city.daily_csv.exists():
                snapshot.write_site_trends(city, all_companies)
            extra = f" and {rendered.relative_to(ROOT)}" if rendered else ""
            print(f"[{city.id}] Wrote {city.site_data_js.relative_to(ROOT)}, new.json, feed.xml{extra}")
        return 0

    companies = [c for c in all_companies if c.tracked and any(c.applies_to(city) for city in active_cities)]
    # "paused until YYYY-MM-DD" in a company's notes skips it until that date (e.g. while a job
    # system is rate-limiting us). Paused companies keep their saved roles; nothing is closed.
    today = datetime.now(timezone.utc).date().isoformat()
    paused = [c for c in companies if (pause_until(c) or "") > today]
    for c in paused:
        print(f"pause {c.name:<28} until {pause_until(c)}")
    # SKIP_SYSTEMS (e.g. "workday"): job systems this machine doesn't check; saved roles are kept,
    # nothing is closed, not counted as failing. Ignored when --workday asks for Workday directly.
    skip_systems = {x.strip() for x in os.environ.get("SKIP_SYSTEMS", "").lower().split(",") if x.strip()}
    if args.workday:
        skip_systems.discard("workday")
    skipped = [c for c in companies if c.system in skip_systems and c not in paused]
    if skipped:
        print(f"skip  {len(skipped)} {', '.join(sorted(skip_systems))} companies (SKIP_SYSTEMS)")
    skipped_keys = {c.key for c in skipped}
    paused_keys = {c.key for c in paused}
    not_checked = paused_keys | skipped_keys
    companies = [c for c in companies if c.key not in not_checked]
    if args.only:
        q = args.only.lower()
        companies = [c for c in companies if q in c.name.lower() or q in c.slug.lower()]
    if args.workday:
        companies = [c for c in companies if c.system == "workday"]

    # Load existing databases once so sources like Workday can reuse saved open-role details.
    dbs = {city.id: load_json(city.jobs_json, {"companies": {}, "jobs": []}) for city in active_cities}
    statuses = {city.id: load_json(city.status_json, {}) for city in active_cities}
    known_by_company = _known_map(list(dbs.values()))
    seen_at = now_utc()

    # Fetch each company's feed ONCE across all active cities.
    fetched: dict[str, list[Job]] = {}
    errors: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        future_to_company = {
            pool.submit(_fetch_company, c, known_by_company.get(c.key, {}), active_cities): c
            for c in companies
        }
        for future in as_completed(future_to_company):
            c = future_to_company[future]
            try:
                fetched[c.key] = future.result()
            except Exception as e:  # one broken feed must not stop the others
                errors[c.key] = f"{type(e).__name__}: {e}"[:300]
                print(f"FAIL  {c.name:<28} {errors[c.key]}", flush=True)

    partial = bool(args.only or args.workday)
    all_broken: list[str] = []
    for city in active_cities:
        broken = apply_feeds_for_city(
            city,
            all_companies,
            companies,
            fetched,
            errors,
            dbs[city.id],
            statuses[city.id],
            seen_at,
            paused_keys=paused_keys,
            skipped_keys=skipped_keys,
            dry_run=args.dry_run,
            debug=args.debug,
            partial=partial,
        )
        for name in broken:
            if name not in all_broken:
                all_broken.append(name)

    if all_broken:
        print(f"\nFeeds failing {FAIL_AFTER}+ runs in a row: {', '.join(all_broken)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
