"""Atlassian's own careers listing (their job system is iCIMS, which has no public feed).
The "All jobs" page carries every job as JSON in its page data (the "careersGallery" block), which
is what this reads. Until Dec 2026 the jobs came from /endpoint/careers/listings; that address still
answers, but with an empty list.
Slug is unused; put "atlassian" in companies.csv.
"""
from __future__ import annotations

import json

from ..http import get
from ..models import Job

NAME = "atlassian"

PAGE = "https://www.atlassian.com/company/careers/all-jobs"


def parse(page: str) -> list[Job]:
    start = page.find('"careersGallery","parameters"')
    start = page.find('"value":[', start) if start >= 0 else -1
    rows = json.JSONDecoder().raw_decode(page, start + len('"value":'))[0] if start >= 0 else []
    if not rows:
        # Atlassian always has jobs open, so an empty list means the page changed. Failing keeps its
        # roles on the site, where an empty result would close them.
        raise ValueError("no job list found (page layout may have changed)")
    jobs = []
    for row in rows:
        j = row["fields"]
        # e.g. "Sydney - Australia -   Sydney,  2000 Australia" -> "Sydney - Australia"
        locs = [" - ".join(p.strip() for p in l.split(" - ")[:2]) for l in j.get("locations") or []]
        jobs.append(
            Job(
                id=str(j["id"]),
                title=(j.get("title") or "").strip(),
                url=f"https://www.atlassian.com/company/careers/details/{j['id']}",
                locations=locs,
                # "Remote - Remote" means the role can be remote from the listed country.
                remote=False,
                posted_at=None,  # the listing has no dates
            )
        )
    return jobs


def fetch(slug: str) -> list[Job]:
    body = get(PAGE, accept="text/html")
    return parse(body.decode("utf-8", "replace") if isinstance(body, bytes) else body)
