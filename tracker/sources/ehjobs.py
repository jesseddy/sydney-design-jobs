"""Employment Hero's public jobs board (employmenthero.com/jobs/organisations/<slug>/), for companies
that link there instead of embedding the careers widget (e.g. Betashares, Fitness Passport).
Slug is the part after /organisations/, e.g. cg7x81q355 or fitness-passport.

The board page carries each job as JSON inside the page (same fields as the widget feed:
id, title, vendor_location_name, workplace_type, created_at), which is what this reads.
"""
from __future__ import annotations

import json
import re
from datetime import datetime

from ..http import get
from ..models import Job
from .employmenthero import AU_PLACE

NAME = "ehjobs"
JOB_START = re.compile(r'\{"id":"[0-9a-f-]{36}","title":"')


def _date(s: str | None) -> str | None:
    if not s:
        return None
    for fmt in ("%d %b %Y", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def fetch(slug: str) -> list[Job]:
    page = get(f"https://employmenthero.com/jobs/organisations/{slug}/", accept="text/html").decode("utf-8", "replace")
    decoder = json.JSONDecoder()
    found: dict[str, Job] = {}
    for m in JOB_START.finditer(page):
        try:
            j, _ = decoder.raw_decode(page, m.start())
        except ValueError:
            continue
        if j["id"] in found or "vendor_location_name" not in j:
            continue
        loc = j.get("vendor_location_name") or ""
        workplace = (j.get("workplace_type") or "").lower()
        found[j["id"]] = Job(
            id=j["id"],
            title=(j.get("title") or "").strip(),
            url=f"https://jobs.employmenthero.com/jobs/{j['id']}",
            locations=[loc] if loc else [],
            remote="remote" in workplace and "hybrid" not in workplace,
            country="Australia" if AU_PLACE.search(loc) else "",
            posted_at=_date(j.get("created_at")),
        )
    if not found and "/jobs/position/" in page:
        raise ValueError("job links found but no job data could be read (page layout may have changed)")
    return list(found.values())
