"""Employment Hero careers widget. Used by many Australian companies that hire with Employment Hero.

Slug is the organisation id from the widget on the company's careers page: look for
  <script src=".../jobs-widget/v1/widget.js" data-org-id="...">
The widget reads its jobs from a public endpoint, which is what this reads.
"""
from __future__ import annotations

import re

from ..http import get_json
from ..models import Job

NAME = "employmenthero"
API = "https://ats-cdn.ehrocks.com/ats/api/v1/embedded/widget/organisations/{org}/jobs?page_index={page}"
MAX_PAGES = 50  # 10 jobs per page; safety stop

# Locations look like "Sydney, New South Wales 2000" with no country, so spot Australian ones.
AU_PLACE = re.compile(
    r"\b(new south wales|victoria|queensland|western australia|south australia|tasmania"
    r"|australian capital territory|northern territory|nsw|vic|qld|act)\b",
    re.I,
)


def fetch(slug: str) -> list[Job]:
    jobs = []
    page = 1
    while page <= MAX_PAGES:
        data = get_json(API.format(org=slug, page=page)).get("data") or {}
        for j in data.get("items") or []:
            loc = j.get("vendor_location_name") or ""
            workplace = (j.get("workplace_type") or "").lower()
            jobs.append(
                Job(
                    id=j["id"],
                    title=(j.get("title") or "").strip(),
                    url=f"https://jobs.employmenthero.com/jobs/{j['id']}",
                    locations=[loc] if loc else [],
                    remote=bool(j.get("remote")) and "remote" in workplace,
                    country="Australia" if AU_PLACE.search(loc) else "",
                    posted_at=j.get("created_at"),
                )
            )
        if page >= (data.get("total_pages") or 1):
            return jobs
        page += 1
    return jobs
