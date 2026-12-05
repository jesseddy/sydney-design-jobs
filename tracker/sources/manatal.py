"""Manatal career pages (<slug>.careers-page.com), e.g. Workyard. Slug is the subdomain: "workyard".

The careers page lists every open job as a card whose data attributes carry the job's id, title,
city and country, and that id is also the job page's address (/jobs/<id>). This reads those
cards, page by page. Manatal shows no posting date, so posted_at stays empty.
"""
from __future__ import annotations

import html
import re

from ..http import get
from ..models import Job

NAME = "manatal"
CARD = re.compile(r'<article class="[^"]*job-card[^"]*">(.*?)</article>', re.S)
ATTR = re.compile(r'data-job-([a-z-]+)="([^"]*)"')
TOTAL = re.compile(r"(\d+)\s+Open Positions?", re.I)
MAX_PAGES = 20


def fetch(slug: str) -> list[Job]:
    base = f"https://{slug}.careers-page.com/"
    found: dict[str, Job] = {}
    total = None
    for page in range(1, MAX_PAGES + 1):
        text = get(base + (f"?page={page}" if page > 1 else ""), accept="text/html").decode("utf-8", "replace")
        if total is None:
            m = TOTAL.search(text)
            total = int(m.group(1)) if m else None
        new = 0
        for card in CARD.findall(text):
            a = {k: html.unescape(v).strip() for k, v in ATTR.findall(card)}
            job_id, title = a.get("id"), a.get("title")
            if not job_id or not title or job_id in found:
                continue
            place = ", ".join(x for x in (a.get("city"), a.get("state"), a.get("country")) if x)
            found[job_id] = Job(
                id=job_id,
                title=title,
                url=f"{base}jobs/{job_id}",
                locations=[place] if place else [],
                remote="remote" in title.lower() and "hybrid" not in title.lower(),
                country=a.get("country", ""),
            )
            new += 1
        if not new or (total is not None and len(found) >= total):
            break
    if total and len(found) < total:
        raise ValueError(f"only read {len(found)} of {total} jobs")
    if total is None and not found:
        raise ValueError("no job list found (page layout may have changed)")
    return list(found.values())
