"""SmartRecruiters postings API. Slug is the company id in jobs.smartrecruiters.com/<slug>."""
from __future__ import annotations

from ..http import get_json
from ..models import Job

NAME = "smartrecruiters"
PAGE = 100


def fetch(slug: str) -> list[Job]:
    jobs = []
    offset = 0
    while True:
        data = get_json(
            f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit={PAGE}&offset={offset}"
        )
        content = data.get("content", [])
        for j in content:
            loc = j.get("location") or {}
            jobs.append(
                Job(
                    id=str(j["id"]),
                    title=j["name"].strip(),
                    url=f"https://jobs.smartrecruiters.com/{slug}/{j['id']}",
                    locations=[l for l in [loc.get("fullLocation") or loc.get("city") or ""] if l],
                    remote=bool(loc.get("remote")),
                    country=loc.get("country") or "",
                    posted_at=j.get("releasedDate"),
                )
            )
        offset += PAGE
        if not content or offset >= data.get("totalFound", 0):
            return jobs
