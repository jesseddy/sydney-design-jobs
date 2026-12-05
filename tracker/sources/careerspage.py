"""Companies that list roles straight on their own careers page, with no job system behind it
(e.g. Silicon Quantum Computing on Webflow). Slug is the careers page without https://, e.g.
"sqc.com/careers".

The careers page is the list of open roles: every link one level below it (sqc.com/careers/ai-engineer)
is a role. Each role page is opened for its JobPosting data (the structured data Google's job
search reads): title, posting date and location. When the posting only says the country, the
page's own Organization address is used for the city (SQC's says Sydney).
"""
from __future__ import annotations

import html
import json
import re
from urllib.parse import urljoin, urlparse

from ..http import get
from ..models import Job
from .sitemap import LD_JSON, _job_posting, _locations

NAME = "careerspage"
HREF = re.compile(r'href="([^"#?]+)"', re.I)
NOT_ROLES = re.compile(r"general[- ]application|expression[- ]of[- ]interest|talent[- ]pool|register[- ]interest", re.I)


def _org_city(page: str) -> str:
    for block in LD_JSON.findall(page):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "Organization":
                a = item.get("address") or {}
                city = (a.get("addressLocality") or "").strip() if isinstance(a, dict) else ""
                if city:
                    return city
    return ""


def _role_urls(slug: str) -> list[str]:
    base = f"https://{slug.rstrip('/')}"
    page = get(base, accept="text/html").decode("utf-8", "replace")
    prefix = urlparse(base).path.rstrip("/") + "/"
    urls = []
    for href in HREF.findall(page):
        url = urljoin(base + "/", href)
        u = urlparse(url)
        if u.netloc != urlparse(base).netloc or not u.path.startswith(prefix):
            continue
        rest = u.path[len(prefix):].strip("/")
        if rest and "/" not in rest and not NOT_ROLES.search(rest):
            urls.append(f"{u.scheme}://{u.netloc}{u.path.rstrip('/')}")
    return list(dict.fromkeys(urls))


def fetch(slug: str) -> list[Job]:
    jobs = []
    for url in _role_urls(slug):
        page = get(url, accept="text/html").decode("utf-8", "replace")
        info = _job_posting(page)
        if not info:
            continue  # a page under /careers/ that isn't a job posting
        title = html.unescape(info.get("title") or "").strip()
        if not title or NOT_ROLES.search(title):
            continue
        locations = _locations(info)
        address = (info.get("jobLocation") or {})
        address = address[0] if isinstance(address, list) and address else address
        raw_country = ((address.get("address") or {}).get("addressCountry") or "") if isinstance(address, dict) else ""
        if isinstance(raw_country, dict):
            raw_country = raw_country.get("name") or ""
        raw_country = raw_country.strip()
        country = "Australia" if raw_country.upper() in ("AU", "AUS", "AUSTRALIA") else raw_country
        if not locations and country:
            city = _org_city(page)
            locations = [f"{city}, {country}"] if city else [country]
        ident = (info.get("identifier") or {}).get("value") if isinstance(info.get("identifier"), dict) else None
        jobs.append(Job(
            id=str(ident or urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]),
            title=title,
            url=url,
            locations=locations,
            country=country,
            posted_at=(info.get("datePosted") or "")[:10] or None,
        ))
    return jobs
