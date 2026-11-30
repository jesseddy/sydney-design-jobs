"""Ashby posting API. Slug is the name in jobs.ashbyhq.com/<slug>."""
from __future__ import annotations

import urllib.parse

from ..http import get_json
from ..models import Job

NAME = "ashby"


def fetch(slug: str) -> list[Job]:
    # Board names can contain spaces (e.g. "Checkbox Technology"), so encode them.
    data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(slug)}")
    jobs = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [
            s.get("location", "") for s in (j.get("secondaryLocations") or [])
        ]
        address = ((j.get("address") or {}).get("postalAddress") or {})
        jobs.append(
            Job(
                id=j["id"],
                title=j["title"].strip(),
                url=j["jobUrl"],
                locations=[l for l in locs if l],
                # isRemote is also true for hybrid roles, so use workplaceType.
                remote=(j.get("workplaceType") or "").lower() == "remote",
                country=address.get("addressCountry") or "",
                posted_at=j.get("publishedAt"),
            )
        )
    return jobs
