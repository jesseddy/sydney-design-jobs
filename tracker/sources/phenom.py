"""Phenom career sites (e.g. IAG). Slug is the site's base path, e.g. careers.iag.com.au/global/en

Phenom search pages carry the jobs for that page as data inside the page (phApp.ddo), 10 at a
time. This reads search-results pages until it has them all.
"""
from __future__ import annotations

import json
import re

from ..http import get
from ..models import Job

NAME = "phenom"
PAGE = 10
MAX_JOBS = 2000  # safety stop
DDO = re.compile(r"phApp\.ddo\s*=\s*(\{.*?\});\s*phApp", re.S)


def _page(base: str, offset: int) -> dict:
    page = get(f"https://{base}/search-results?from={offset}&s=1", accept="text/html").decode("utf-8", "replace")
    m = DDO.search(page)
    if not m:
        raise ValueError("no job data on the Phenom search page (site layout may have changed)")
    return json.loads(m.group(1)).get("eagerLoadRefineSearch") or {}


def _slug(title: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")


def fetch(slug: str) -> list[Job]:
    base = slug.rstrip("/")
    jobs, offset, total = [], 0, None
    while True:
        result = _page(base, offset)
        total = result.get("totalHits") if total is None else total
        batch = (result.get("data") or {}).get("jobs") or []
        for j in batch:
            title = (j.get("title") or "").strip()
            locs = j.get("multi_location") or [j.get("location") or j.get("cityStateCountry") or ""]
            jobs.append(
                Job(
                    id=str(j.get("jobId") or j.get("jobSeqNo")),
                    title=title,
                    url=f"https://{base}/job/{j.get('jobSeqNo')}/{_slug(title)}",
                    locations=[l for l in locs if l],
                    country=j.get("country") or "",
                    posted_at=j.get("dateCreated") or j.get("postedDate"),
                )
            )
        offset += PAGE
        if not batch or offset >= min(total or 0, MAX_JOBS):
            return jobs
