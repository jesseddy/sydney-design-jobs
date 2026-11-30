"""Teamtailor RSS feed. Slug is the careers site host, e.g. careers.nuix.com."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from ..http import get
from ..models import Job

NAME = "teamtailor"
TT = "{https://teamtailor.com/locations}"


def fetch(slug: str) -> list[Job]:
    root = ET.fromstring(get(f"https://{slug}/jobs.rss", accept="application/rss+xml"))
    jobs = []
    for item in root.iter("item"):
        locs, countries = [], []
        for loc in item.iter(f"{TT}location"):
            locs.append(loc.findtext(f"{TT}name") or loc.findtext(f"{TT}city") or "")
            countries.append(loc.findtext(f"{TT}country") or "")
        pub = item.findtext("pubDate")
        jobs.append(
            Job(
                id=item.findtext("guid") or item.findtext("link"),
                title=(item.findtext("title") or "").strip(),
                url=item.findtext("link") or "",
                locations=[l for l in locs if l],
                remote=(item.findtext("remoteStatus") or "") == "fully",
                country=next((c for c in countries if c), ""),
                posted_at=parsedate_to_datetime(pub).isoformat() if pub else None,
            )
        )
    return jobs
