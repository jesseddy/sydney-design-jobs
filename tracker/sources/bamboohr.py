"""BambooHR career pages (e.g. Shippit). Slug is the name in <slug>.bamboohr.com

The careers page loads its jobs from https://<slug>.bamboohr.com/careers/list (JSON).
That list has no posting date, so design-looking roles are opened (/careers/<id>/detail)
to get one. Note: BambooHR answers for any name, so check a new slug's list is really the
company's (an unknown name returns an empty list or an HTML page, not an error).
"""
from __future__ import annotations

from ..filters import is_design_title
from ..http import get_json
from ..models import Job

NAME = "bamboohr"


def _place(entry: dict) -> list[str]:
    out = []
    ats = entry.get("atsLocation") or {}
    a = ", ".join(p for p in (ats.get("city"), ats.get("state") or ats.get("province"), ats.get("country")) if p)
    if a:
        out.append(a)
    loc = entry.get("location") or {}
    b = ", ".join(p for p in (loc.get("city"), loc.get("state")) if p)
    if b and b not in a:
        out.append(b)
    return out


def fetch(slug: str) -> list[Job]:
    data = get_json(f"https://{slug}.bamboohr.com/careers/list")
    jobs = []
    for j in data.get("result") or []:
        title = (j.get("jobOpeningName") or "").strip()
        country = ((j.get("atsLocation") or {}).get("country")) or ""
        job = Job(
            id=str(j["id"]),
            title=title,
            url=f"https://{slug}.bamboohr.com/careers/{j['id']}",
            locations=_place(j),
            remote=bool(j.get("isRemote")),
            country=country,
        )
        if is_design_title(title):
            info = (get_json(f"https://{slug}.bamboohr.com/careers/{j['id']}/detail").get("result") or {}).get("jobOpening") or {}
            job.posted_at = info.get("datePosted")
            job.url = info.get("jobOpeningShareUrl") or job.url
        jobs.append(job)
    return jobs
