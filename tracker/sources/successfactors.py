"""SAP SuccessFactors career sites (e.g. ANZ). Slug is the careers site host, e.g. careers.anz.com.

These sites have an RSS feed of jobs. By default it returns only 20, so ask for more with rows=.
Item titles look like "Senior Product Designer (Sydney, AU)".
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from ..http import get
from ..models import Job

NAME = "successfactors"
ROWS = 1000
TITLE_LOC = re.compile(r"^(.*)\s+\(([^()]*)\)\s*$")
JOB_ID = re.compile(r"/(\d{5,})/?$")


def _parse_pub(pub: str | None) -> str | None:
    if not pub:
        return None
    try:
        return parsedate_to_datetime(pub).isoformat()
    except (TypeError, ValueError):
        return None


def fetch(slug: str) -> list[Job]:
    root = ET.fromstring(
        get(f"https://{slug}/services/rss/job/?locale=en_US&rows={ROWS}", accept="application/rss+xml")
    )
    jobs = []
    for item in root.iter("item"):
        raw = (item.findtext("title") or "").strip()
        m = TITLE_LOC.match(raw)
        title, loc = (m.group(1), m.group(2)) if m else (raw, "")
        link = (item.findtext("link") or "").strip()
        jid = JOB_ID.search(link)
        pub = item.findtext("pubDate")
        jobs.append(
            Job(
                id=jid.group(1) if jid else link,
                title=title.strip(),
                url=link,
                locations=[loc] if loc else [],
                posted_at=_parse_pub(pub),
            )
        )
    return jobs
