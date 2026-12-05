"""Careers sites with no feed, read from their sitemap plus each job page's JobPosting data.
Used for NAB (careers.nab.com.au) and, as "attrax", for Endeavour Group. Slug is the careers
site host.

The sitemap lists every open job; the job's address gives a rough title (and, on Attrax sites,
a location): /job/senior-ux-designer-design-technologist-in-sydney-nsw-2000-jid-14115
Roles that look like design roles are then opened to read the exact title, location and posting
date from the page's JobPosting data (the structured data Google's job search reads).
"""
from __future__ import annotations

import html
import json
import re

from ..filters import is_design_title
from ..http import get
from ..models import Job

NAME = "sitemap"
LOC = re.compile(r"<loc>\s*([^<]+?)\s*</loc>")
JOB_PATH = re.compile(r"/jobs?/([a-z0-9][a-z0-9-]{4,})/?$", re.I)
NOT_JOBS = {"search", "alerts", "favourites", "saved"}
ATTRAX_ID = re.compile(r"-jid-(\d+)$")
LD_JSON = re.compile(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', re.S)
STATES = {"nsw", "vic", "qld", "wa", "sa", "tas", "act", "nt", "nz", "au"}
TLD_COUNTRY = {
    ".au": "Australia",
    ".nz": "New Zealand",
    ".uk": "United Kingdom",
    ".ca": "Canada",
    ".sg": "Singapore",
}


def _host_country(host: str) -> str:
    h = host.lower().split("/", 1)[0].split(":", 1)[0].rstrip(".")  # slug may include a path
    for suffix, name in TLD_COUNTRY.items():
        if h.endswith(suffix):
            return name
    return ""


def _country(info: dict) -> str:
    places = info.get("jobLocation") or []
    places = places if isinstance(places, list) else [places]
    for p in places:
        a = (p.get("address") or {}) if isinstance(p, dict) else {}
        c = a.get("addressCountry")
        if isinstance(c, dict):
            c = c.get("name") or ""
        c = (c or "").strip()
        if c:
            return "Australia" if c.upper() in ("AU", "AUS", "AUSTRALIA") else c
    return ""


def _words(text: str) -> str:
    return " ".join(w.upper() if w in STATES else w.capitalize() for w in text.split("-") if w)


def _rough(slug_text: str) -> tuple[str, str]:
    """Rough title and location from the job address.
    Attrax: 'senior-ux-designer-in-sydney-nsw-2000' -> ('Senior Ux Designer', 'Sydney NSW 2000').
    Others (NAB): no separate location, so the whole address is used for both; it still contains
    the place names (e.g. '...-nsw-australia') that the Sydney filter looks for."""
    title, sep, place = slug_text.rpartition("-in-")
    if sep and title:
        return _words(title), _words(place)
    return _words(slug_text), _words(slug_text)


def _job_posting(page: str) -> dict:
    for block in LD_JSON.findall(page):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return {}


def _locations(info: dict) -> list[str]:
    places = info.get("jobLocation") or []
    places = places if isinstance(places, list) else [places]
    out = []
    for p in places:
        a = (p.get("address") or {}) if isinstance(p, dict) else {}
        locality = (a.get("addressLocality") or "").strip()
        if locality.isupper():  # "SYDNEY, NSW, 2000" -> "Sydney, NSW, 2000"
            locality = " ".join(w if w.lower().strip(",") in STATES else w.capitalize() for w in locality.split())
        region = (a.get("addressRegion") or "").strip()
        parts = [locality] + ([region] if region and region.lower() not in locality.lower() else [])
        country = (a.get("addressCountry") or "").strip()
        if country and country.upper() not in ("AU", "AUS", "AUSTRALIA"):
            parts.append(country)
        text = ", ".join(x for x in parts if x)
        if text:
            out.append(text)
    return out


def _job_urls(host: str) -> list[str]:
    index = get(f"https://{host}/sitemap.xml", accept="application/xml").decode("utf-8", "replace")
    locs = LOC.findall(index)
    subs = [u for u in locs if u.lower().endswith(".xml")]
    if subs:
        wanted = [u for u in subs if re.search(r"vacanc|job", u, re.I)] or subs
        locs = []
        for sm in wanted:
            locs += LOC.findall(get(sm, accept="application/xml").decode("utf-8", "replace"))
    urls = []
    for u in locs:
        m = JOB_PATH.search(u)
        if m and m.group(1).lower() not in NOT_JOBS:
            urls.append(u)
    return list(dict.fromkeys(urls))


def fetch(slug: str) -> list[Job]:
    jobs = []
    default_country = _host_country(slug)
    for url in _job_urls(slug):
        slug_text = JOB_PATH.search(url).group(1)
        attrax = ATTRAX_ID.search(slug_text)
        jid = attrax.group(1) if attrax else slug_text
        title, place = _rough(ATTRAX_ID.sub("", slug_text))
        job = Job(id=jid, title=title, url=url, locations=[place] if place else [], country=default_country)
        if is_design_title(title):
            info = _job_posting(get(url, accept="text/html").decode("utf-8", "replace"))
            if info:
                job.title = html.unescape(info.get("title") or title).strip()
                job.locations = _locations(info) or job.locations
                job.country = _country(info) or job.country
                job.posted_at = info.get("datePosted")
        jobs.append(job)
    return jobs
