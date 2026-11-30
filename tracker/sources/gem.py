"""Gem job boards. Slug is the name in jobs.gem.com/<slug>."""
from __future__ import annotations

from ..http import get_json
from ..models import Job

NAME = "gem"


def fetch(slug: str) -> list[Job]:
    data = get_json(f"https://api.gem.com/job_board/v0/{slug}/job_posts/")
    jobs = []
    for j in data:
        loc = (j.get("location") or {}).get("name") or ""
        offices = [o.get("name", "") for o in (j.get("offices") or []) if o.get("name")]
        jobs.append(
            Job(
                id=str(j["id"]),
                title=(j.get("title") or "").strip(),
                url=j.get("absolute_url") or "",
                locations=[l for l in dict.fromkeys([loc] + offices) if l],
                remote=(j.get("location_type") or "").lower() == "remote",
                posted_at=j.get("first_published_at") or j.get("updated_at"),
            )
        )
    return jobs
