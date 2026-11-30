"""Breezy HR job boards (e.g. Stake). Slug is the name in <slug>.breezy.hr

Breezy boards publish their open jobs as JSON at https://<slug>.breezy.hr/json
"""
from __future__ import annotations

from ..http import get_json
from ..models import Job

NAME = "breezy"


def _place(loc: dict) -> str:
    if not isinstance(loc, dict):
        return ""
    if loc.get("name"):
        return loc["name"]
    parts = [loc.get("city"), (loc.get("state") or {}).get("name"), (loc.get("country") or {}).get("name")]
    return ", ".join(p for p in parts if p)


def fetch(slug: str) -> list[Job]:
    data = get_json(f"https://{slug}.breezy.hr/json")
    jobs = []
    for j in data:
        locs = [j.get("location") or {}] + [l for l in (j.get("locations") or []) if l]
        names = [n for n in dict.fromkeys(_place(l) for l in locs) if n]
        primary = j.get("location") or {}
        jobs.append(
            Job(
                id=str(j["id"]),
                title=(j.get("name") or "").strip(),
                url=j.get("url") or f"https://{slug}.breezy.hr/p/{j['id']}",
                locations=names,
                remote=bool(primary.get("is_remote")),
                country=((primary.get("country") or {}).get("name")) or "",
                posted_at=j.get("published_date"),
            )
        )
    return jobs
