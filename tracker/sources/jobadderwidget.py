"""Careers pages that show jobs with JobAdder's jobs widget (e.g. Ubank). Slug is the widget key,
then "@", then the careers page address without https://, e.g.
AU5_lupbc3cbigbuvhwkwwanoak7uu@www.ubank.com.au/why-ubank/join-our-team

The key is in the page's JobAdder settings (a "_jaJobsSettings" script). The widget sends the job
list as ready-made HTML. Each job lists its classifications (category, sub category, location,
work type) as plain names with nothing saying which is which, so locations are picked out by
JobAdder's standard Australian location names. Links open the role on the company's own careers
page (?ja-job=<id>), as the widget does.
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import datetime

from ..http import get
from ..models import Job

NAME = "jobadderwidget"

API = "https://apps.jobadder.com/widgets/V1/Jobs/RenderJobList"

# JobAdder's standard location names. "Sydney / Melbourne" style values are split on "/".
PLACES = {
    "Sydney", "NSW Other", "Melbourne", "VIC Other", "Brisbane", "Gold Coast", "QLD Other",
    "Perth", "WA Other", "Adelaide", "SA Other", "Hobart", "TAS Other", "ACT", "Northern Territory",
    "Australia", "Remote (In Aus)",
}

_JOB = re.compile(r'<div class="job">(.*?)(?=<div class="job">|\Z)', re.S)
_ID = re.compile(r'data-job-id="(\d+)"')
_TITLE = re.compile(r'<h2 class="title">.*?<a[^>]*>(.*?)</a>', re.S)
_CLASS = re.compile(r"<li[^>]*>(.*?)</li>", re.S)
_DATE = re.compile(r'class="date-posted"[^>]*>\s*([^<]+?)\s*<')


def _text(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", value)).strip()


def _date(text: str | None) -> str | None:
    """ISO date from the widget's day/month/year, e.g. "4/12/2026"."""
    if not text:
        return None
    try:
        return datetime.strptime(text.strip(), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def _places(classifications: list[str]) -> list[str]:
    places = []
    for c in classifications:
        # Some boards name offices instead ("Sydney Office", e.g. Teachers Health): drop " Office".
        c = re.sub(r"\s+office$", "", c, flags=re.I)
        parts = [p.strip() for p in c.split("/")]
        if c in PLACES or any(p in PLACES for p in parts):
            places.extend(p for p in parts if p)
    return list(dict.fromkeys(places))


def parse(widget_html: str, page_url: str) -> list[Job]:
    jobs = []
    for block in _JOB.findall(widget_html):
        jid, title = _ID.search(block), _TITLE.search(block)
        if not jid or not title:
            continue
        places = _places([_text(c) for c in _CLASS.findall(block)])
        date = _DATE.search(block)
        jobs.append(
            Job(
                id=jid.group(1),
                title=_text(title.group(1)),
                url=f"{page_url}?ja-job={jid.group(1)}",
                locations=places,
                country="Australia" if places else "",
                posted_at=_date(date.group(1) if date else None),
            )
        )
    return jobs


def _unwrap(body: str) -> str:
    """The widget answers as JSONP: cb("<html>"). Return the HTML."""
    return json.loads(body[body.index("(") + 1 : body.rindex(")")])


def fetch(slug: str) -> list[Job]:
    key, _, page = slug.partition("@")
    page_url = page if page.startswith("http") else f"https://{page}"
    query = urllib.parse.urlencode(
        {"key": key, "jobsPerPage": 200, "showDatePosted": "true", "showClassifications": "true", "callback": "cb"}
    )
    body = get(f"{API}?{query}", accept="application/javascript, */*").decode("utf-8")
    return parse(_unwrap(body), page_url)
