"""Lever postings API. Slug is the name in jobs.lever.co/<slug>."""
from __future__ import annotations

from datetime import datetime, timezone

from ..http import get_json
from ..models import Job

NAME = "lever"


def fetch(slug: str) -> list[Job]:
    data = get_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    jobs = []
    for j in data:
        cats = j.get("categories") or {}
        locs = cats.get("allLocations") or ([cats["location"]] if cats.get("location") else [])
        created = j.get("createdAt")
        posted = (
            datetime.fromtimestamp(created / 1000, tz=timezone.utc).isoformat(timespec="seconds")
            if created
            else None
        )
        jobs.append(
            Job(
                id=j["id"],
                title=j["text"].strip(),
                url=j["hostedUrl"],
                locations=locs,
                remote=(j.get("workplaceType") or "").lower() == "remote",
                country=j.get("country") or "",
                posted_at=posted,
            )
        )
    return jobs
