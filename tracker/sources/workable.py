"""Workable widget API. Slug is the account name in apply.workable.com/<slug>."""
from __future__ import annotations

from ..http import get_json
from ..models import Job

NAME = "workable"


def fetch(slug: str) -> list[Job]:
    data = get_json(f"https://apply.workable.com/api/v1/widget/accounts/{slug}")
    jobs = []
    for j in data.get("jobs", []):
        locs = [
            ", ".join(p for p in (l.get("city"), l.get("region"), l.get("country")) if p)
            for l in (j.get("locations") or [])
            if not l.get("hidden")
        ]
        jobs.append(
            Job(
                id=j["shortcode"],
                title=j["title"].strip(),
                url=j["url"],
                locations=locs,
                remote=bool(j.get("telecommuting")),
                country=j.get("country") or "",
                posted_at=j.get("published_on"),  # date only, no time
            )
        )
    return jobs
