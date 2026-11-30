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

NEW_DAYS = 14
# The site's public address, for links inside the feeds. The SITE_URL environment variable
# (a repo variable in GitHub Actions) overrides it, e.g. after moving to your own domain.
SITE_URL = (os.environ.get("SITE_URL") or "https://jesseddy.github.io/sydney-design-jobs").rstrip("/")


def _when(iso: str) -> datetime:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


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


def write_feeds(site_dir: Path, db: dict, checked_at: str | None) -> None:
    now = _when(checked_at) if checked_at else datetime.now(timezone.utc)
    roles = new_roles(db, now)
    site = SITE_URL or None

    data = {
        "about": ("New UX and product design roles in Sydney, from company careers pages. "
                  f"Lists roles first seen in the last {NEW_DAYS} days that are still open, newest first. "
                  "To report only what's new since your last check, compare each role's id or first_seen."),
        "site": site,
        "checked_at": checked_at,
        "days": NEW_DAYS,
        "count": len(roles),
        "roles": [{
            "id": j["id"],
            "title": j["title"],
            "company": j["company"],
            "location": j.get("location") or "",
            "url": j["url"],
            "posted_at": j.get("posted_at"),
            "first_seen": j["first_seen"],
        } for j in roles],
    }
    (site_dir / "new.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    items = []
    for j in roles:
        where = f" · {j['location']}" if j.get("location") else ""
        items.append(
            "    <item>\n"
            f"      <title>{escape(j['title'])} at {escape(j['company'])}</title>\n"
            f"      <link>{escape(j['url'])}</link>\n"
            f"      <guid isPermaLink=\"false\">{escape(j['id'])}</guid>\n"
            f"      <pubDate>{format_datetime(_when(j['first_seen']))}</pubDate>\n"
            f"      <description>{escape(j['company'] + where)}</description>\n"
            "    </item>\n")
    channel_link = site or "https://example.com"  # RSS needs a link; replaced once SITE_URL is set
    self_link = f'    <atom:link href="{escape(site)}/feed.xml" rel="self" type="application/rss+xml"/>\n' if site else ""
    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        "    <title>Sydney Product Design Jobs: new roles</title>\n"
        f"    <link>{escape(channel_link)}</link>\n"
        + self_link +
        "    <description>New UX and product design roles in Sydney, straight from company careers pages.</description>\n"
        "    <language>en-au</language>\n"
        f"    <lastBuildDate>{format_datetime(now)}</lastBuildDate>\n"
        + "".join(items) +
        "  </channel>\n"
        "</rss>\n")
    (site_dir / "feed.xml").write_text(rss)
