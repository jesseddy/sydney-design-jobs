"""New-role feeds for people and assistants: site/new.json and site/feed.xml.

Both list design roles the tracker found *after* it started watching their company (so not the
roles that were already up on day one), that are still open, first seen in the last NEW_DAYS days.
Newest first. They're rewritten on every run, next to site/data.js.

new.json is for assistants (Claude, ChatGPT) on a schedule: "check this URL and tell me about
anything added since you last looked". Each role has a stable id and a first_seen time to compare.
feed.xml is the same list as RSS, for feed readers, Slack and email services.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

from .cities import City, default_city

NEW_DAYS = 14
# The default site's public address, for links inside the feeds. SITE_URL overrides the default
# city; SITE_URL_<CITY_ID> (e.g. SITE_URL_MELBOURNE) overrides a specific city.
SITE_URL = (os.environ.get("SITE_URL") or "https://jesseddy.github.io/sydney-design-jobs").rstrip("/")


def site_url_for(city: City) -> str:
    """Public address of a city's board. Order: SITE_URL_<CITY_ID> env var, then (default city
    only) SITE_URL, then site_url in cities.json. A non-default city with no site_url is assumed
    to be published under the default site, at its site_dir (site/melbourne -> <default>/melbourne)."""
    per_city = os.environ.get(f"SITE_URL_{city.id.upper()}")
    if per_city:
        return per_city.rstrip("/")
    default = default_city()
    if city.id == default.id:
        return (os.environ.get("SITE_URL") or city.site_url or SITE_URL).rstrip("/")
    if city.site_url:
        return city.site_url.rstrip("/")
    try:
        rel = city.site_dir.relative_to(default.site_dir).as_posix()
    except ValueError:
        return ""  # published somewhere else: set site_url in cities.json
    return f"{site_url_for(default)}/{rel}"


def _when(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def new_roles(db: dict, now: datetime) -> list[dict]:
    since = now - timedelta(days=NEW_DAYS)
    def recent(j: dict) -> bool:
        # The company's own date wins when it has one, so a role posted months ago that we've only
        # just started counting (e.g. after a filter change) isn't announced as new.
        if j.get("posted_at"):
            return j["posted_at"][:10] >= since.strftime("%Y-%m-%d")
        return _when(j["first_seen"]) >= since
    roles = [j for j in db["jobs"] if not j.get("closed_at") and not j.get("seeded") and recent(j)]
    roles.sort(key=lambda j: j["first_seen"], reverse=True)
    return roles


def write_feeds(site_dir: Path, db: dict, checked_at: str | None, *, city: City | None = None) -> None:
    city = city or default_city()
    now = _when(checked_at) if checked_at else datetime.now(timezone.utc)
    roles = new_roles(db, now)
    site = site_url_for(city) or None

    data = {
        "about": (f"New UX and product design roles in {city.name}, from company careers pages. "
                  f"Lists roles first seen in the last {NEW_DAYS} days that are still open, newest first. "
                  "To report only what's new since your last check, compare each role's id or first_seen."),
        "city": city.id,
        "site": site,
        "checked_at": checked_at,
        "days": NEW_DAYS,
        "count": len(roles),
        "roles": [{
            "id": j.get("first_id", j["id"]),
            "title": j["title"],
            "company": j["company"],
            "location": j.get("location") or "",
            "url": j["url"],
            "posted_at": j.get("posted_at"),
            "first_seen": j["first_seen"],
        } for j in roles],
    }
    site_dir.mkdir(parents=True, exist_ok=True)
    (site_dir / "new.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    items = []
    for j in roles:
        where = f" · {j['location']}" if j.get("location") else ""
        items.append(
            "    <item>\n"
            f"      <title>{escape(j['title'])} at {escape(j['company'])}</title>\n"
            f"      <link>{escape(j['url'])}</link>\n"
            f"      <guid isPermaLink=\"false\">{escape(j.get('first_id', j['id']))}</guid>\n"
            f"      <pubDate>{format_datetime(_when(j['first_seen']))}</pubDate>\n"
            f"      <description>{escape(j['company'] + where)}</description>\n"
            "    </item>\n")
    channel_link = site or "https://example.com"  # RSS needs a link; replaced once SITE_URL is set
    self_link = f'    <atom:link href="{escape(site)}/feed.xml" rel="self" type="application/rss+xml"/>\n' if site else ""
    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{escape(city.title)}: new roles</title>\n"
        f"    <link>{escape(channel_link)}</link>\n"
        + self_link +
        f"    <description>New UX and product design roles in {escape(city.name)}, straight from company careers pages.</description>\n"
        f"    <language>{escape(city.rss_language)}</language>\n"
        f"    <lastBuildDate>{format_datetime(now)}</lastBuildDate>\n"
        + "".join(items) +
        "  </channel>\n"
        "</rss>\n")
    (site_dir / "feed.xml").write_text(rss)
