"""Avature career sites (e.g. Woolworths, Macquarie). Slug is the site's base path, e.g.
careers.woolworthsgroup.com.au/en_GB/apply or recruitment.macquarie.com/en_US/careers

Avature's RSS feed only ever returns 20 jobs, so this reads the search results page instead,
once per design keyword below, and combines the results. It reads the page's HTML, so a
redesign of the careers site can break it (the run will then report 0 jobs or an error).
Only the first page of results per keyword is read.
"""
from __future__ import annotations

import html
import re
import urllib.parse
from datetime import datetime

from ..http import get
from ..models import Job

NAME = "avature"
KEYWORDS = ["designer", "product design", "UX", "service design", "design system", "user research", "design lead"]

ARTICLE = re.compile(r'<article[^>]*article--result.*?</article>', re.S)
TITLE_LINK = re.compile(
    r'article__header__text__title[^>]*>\s*<a[^>]*href="([^"]*JobDetail[^"]*)"[^>]*>\s*(.*?)\s*</a>', re.S
)
LOCATION = re.compile(r'class="[^"]*location[^"]*"[^>]*>\s*([^<]+)', re.S)
# Some sites (e.g. Macquarie) label fields with an icon: <img alt="Office Location:"> <p>Sydney Office</p>
ICON_FIELD = re.compile(r'<img[^>]*alt="([^"]*)"[^>]*>\s*<p>\s*([^<]+?)\s*</p>', re.S)
TAG = re.compile(r"<[^>]+>")
JOB_ID = re.compile(r"(?:jobId=|/)(\d{4,})(?:[/?&]|$)")


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", s))).strip()


def _parse_date(s: str) -> str | None:
    for fmt in ("%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def fetch(slug: str) -> list[Job]:
    found: dict[str, Job] = {}
    for kw in KEYWORDS:
        page = get(
            f"https://{slug}/SearchJobs/?search={urllib.parse.quote(kw)}", accept="text/html"
        ).decode("utf-8", "replace")
        for block in ARTICLE.findall(page):
            m = TITLE_LINK.search(block)
            if not m:
                continue
            url = html.unescape(m.group(1)).split("?source=")[0]
            jid = JOB_ID.search(url)
            key = jid.group(1) if jid else url
            if key in found:
                continue
            locs = [_text(l) for l in LOCATION.findall(block)]
            posted = None
            for label, value in ICON_FIELD.findall(block):
                label = label.lower()
                if "location" in label:
                    locs.append(_text(value))
                elif "date" in label:
                    posted = _parse_date(_text(value))
            found[key] = Job(
                id=key,
                title=_text(m.group(2)),
                url=url,
                locations=[l for l in dict.fromkeys(locs) if l],
                posted_at=posted,  # only some sites show a posting date
            )
    return list(found.values())
