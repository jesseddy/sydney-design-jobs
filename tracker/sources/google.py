"""Google's own careers site (google.com/about/careers), which also lists DeepMind and YouTube roles.
Slug is the location to search, e.g. "Sydney" (no commas: companies.csv is comma-separated).

There's no public feed. Each results page carries its 20 jobs as data inside the page
(the 'ds:1' block): id, title, locations and dates. This reads that, page by page.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from urllib.parse import urlencode

from ..http import get
from ..models import Job

NAME = "google"
BASE = "https://www.google.com/about/careers/applications/jobs/results"
MAX_PAGES = 25  # 20 jobs a page; safety stop
COUNTRY_NAMES = {
    "AU": "Australia",
    "CA": "Canada",
    "GB": "United Kingdom",
    "NZ": "New Zealand",
    "SG": "Singapore",
    "US": "United States",
}


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def _page(location: str, page: int) -> tuple[list, int]:
    params = {"location": location}
    if page > 1:
        params["page"] = page
    html = get(f"{BASE}?{urlencode(params)}", accept="text/html").decode("utf-8", "replace")
    start = html.find("key: 'ds:1'")
    if start < 0:
        raise ValueError("job data not found in page (page layout may have changed)")
    data, _ = json.JSONDecoder().raw_decode(html, html.find("data:", start) + len("data:"))
    jobs = data[0] or []
    total = data[2] if len(data) > 2 and isinstance(data[2], int) else len(jobs)
    return jobs, total


def fetch(slug: str) -> list[Job]:
    found: dict[str, Job] = {}
    total = None
    for page in range(1, MAX_PAGES + 1):
        rows, total = _page(slug, page)
        for r in rows:
            job_id, title = str(r[0]), (r[1] or "").strip()
            places = r[9] or []
            locations = [p[0] for p in places if p and p[0]]
            published = r[13] or r[12]
            posted = (
                datetime.fromtimestamp(published[0], timezone.utc).date().isoformat()
                if published and published[0] else None
            )
            codes = [p[-1] for p in places if p and isinstance(p[-1], str) and p[-1]]
            # Every country the role is in ("Australia; Singapore"), so each city's filter can match.
            country = "; ".join(dict.fromkeys(COUNTRY_NAMES.get(c, c) for c in codes))
            found[job_id] = Job(
                id=job_id,
                title=title,
                url=f"{BASE}/{job_id}-{_slug(title)}",
                locations=locations,
                remote=False,
                country=country,
                posted_at=posted,
            )
        if not rows or len(found) >= total:
            break
    if total and len(found) < total:
        raise ValueError(f"only read {len(found)} of {total} jobs")
    return list(found.values())
