"""Atlassian's own careers listing (their job system is iCIMS, which has no public feed).
The careers site loads every job from one endpoint, which is what this reads.
Slug is unused; put "atlassian" in companies.csv.
"""
from __future__ import annotations

from datetime import datetime

from ..http import get_json
from ..models import Job

NAME = "atlassian"


def _updated(j: dict) -> str | None:
    """'2026-11-19 01:12 AM' -> '2026-11-19'. The listing's only date: when the posting was last updated."""
    raw = ((j.get("portalJobPost") or {}).get("updatedDate") or "").strip()
    try:
        return datetime.strptime(raw, "%Y-%m-%d %I:%M %p").date().isoformat()
    except ValueError:
        return None


def fetch(slug: str) -> list[Job]:
    data = get_json("https://www.atlassian.com/endpoint/careers/listings")
    jobs = []
    for j in data:
        locs = j.get("locations") or []
        if isinstance(locs, str):
            locs = [locs]
        # e.g. "Sydney - Australia -   Sydney,  2000 Australia" -> "Sydney - Australia"
        locs = [" - ".join(p.strip() for p in l.split(" - ")[:2]) for l in locs]
        jobs.append(
            Job(
                id=str(j["id"]),
                title=(j.get("title") or "").strip(),
                url=f"https://www.atlassian.com/company/careers/details/{j['id']}",
                locations=locs,
                # "Remote - Remote" means the role can be remote from the listed country.
                remote=False,
                posted_at=None,  # the listing only has a "last updated" date, not a posting date
                updated_at=_updated(j),
            )
        )
    return jobs
