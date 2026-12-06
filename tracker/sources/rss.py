"""Job boards that publish an RSS feed (e.g. SBS). Slug is the feed address without https://,
e.g. careers.sbs.com.au/adlogic-jobs/rss

RSS has no standard place for a job's location. Boards built on Adlogic (SBS) put it in a
<category> like "Australia - NSW/Sydney", which this turns into "Sydney, NSW, Australia". Other
categories (job type, department) are ignored. A feed whose items carry no location gives jobs
with no location, which the tracker treats as unknown.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

from ..http import get
from ..models import Job

NAME = "rss"

# "Australia - NSW/Sydney" (Adlogic): country - state/city
_ADLOGIC_PLACE = re.compile(r"^\s*([A-Za-z .]+?)\s*-\s*([A-Za-z .]+?)\s*/\s*(.+?)\s*$")
_PLACE_WORDS = re.compile(r"\b(australia|new zealand|nsw|vic|qld|act|tas|wa|sa|nt|remote)\b", re.I)


def _text(value: str | None) -> str:
    # Some feeds (SBS) escape "&" again inside CDATA, so "&amp;" arrives literally: decode it.
    return html.unescape(value or "").strip()


def _place(category: str) -> str | None:
    """A location from a category, or None when the category isn't a place."""
    m = _ADLOGIC_PLACE.match(_text(category))
    if m and _PLACE_WORDS.search(m.group(1) + " " + m.group(2)):
        country, state, city = m.groups()
        return f"{city}, {state}, {country}"
    return None


def _date(text: str | None) -> str | None:
    """ISO date (YYYY-MM-DD) from an RSS pubDate, which some feeds give without a time."""
    if not text:
        return None
    text = text.strip()
    try:
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError):
        pass
    for fmt in ("%a, %d %b %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse(xml: bytes | str) -> list[Job]:
    root = ET.fromstring(xml)
    jobs = []
    for item in root.iter("item"):
        title = _text(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or "").strip()
        if not title or not link:
            continue
        # A stable id: the last number in the link or guid (Adlogic's job number), else the link.
        nums = re.findall(r"\d{4,}", guid or link)
        places = [p for p in (_place(c.text or "") for c in item.findall("category")) if p]
        jobs.append(
            Job(
                id=nums[-1] if nums else (guid or link),
                title=title,
                url=link,
                locations=list(dict.fromkeys(places)),
                posted_at=_date(item.findtext("pubDate")),
            )
        )
    return jobs


def fetch(slug: str) -> list[Job]:
    url = slug if slug.startswith("http") else f"https://{slug}"
    return parse(get(url, accept="application/rss+xml, application/xml, text/xml"))
