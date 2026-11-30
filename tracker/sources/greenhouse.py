"""Greenhouse job board API. Slug is the board name in boards.greenhouse.io/<slug>."""
from __future__ import annotations

from ..http import get_json
from ..models import Job

NAME = "greenhouse"


def fetch(slug: str) -> list[Job]:
    data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    jobs = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name") or ""
        jobs.append(
            Job(
                id=str(j["id"]),
                title=j["title"].strip(),
                url=j["absolute_url"],
                locations=[p.strip() for p in loc.split(";") if p.strip()],
                posted_at=j.get("first_published") or j.get("updated_at"),
            )
        )
    return jobs
