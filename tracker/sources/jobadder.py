"""Job boards that publish a JobAdder job feed (e.g. Hireup). Slug is the feed address without
https://, e.g. jobs.hireup.link/xml/

The feed is JobAdder's job-board XML turned into JSON: {"Fields": ..., "Job": [...]}. Each job
lists its classifications (category, sub category, location, work type) as plain names, so the
feed's own "Location" field says which of them are places. Links go to JobAdder's page for the
role, which shows the full ad and the application form.
"""
from __future__ import annotations

import json

from ..http import get
from ..models import Job

NAME = "jobadder"


def _list(value) -> list:
    """The feed gives a single item instead of a one-item list: always return a list."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _place_names(feed: dict) -> set[str]:
    """Every value of the feed's "Location" field, e.g. "Sydney", "Melbourne"."""
    names: set[str] = set()
    for field in _list((feed.get("Fields") or {}).get("Field")):
        if (field.get("@attributes") or {}).get("name") == "Location":
            for value in _list((field.get("Values") or {}).get("Value")):
                names.add((value.get("@attributes") or {}).get("name", ""))
    return names


def parse(feed: dict) -> list[Job]:
    places = _place_names(feed)
    jobs = []
    for item in _list(feed.get("Job")):
        attrs = item.get("@attributes") or {}
        title = (item.get("Title") or "").strip()
        url = ((item.get("Apply") or {}).get("Url") or "").strip()
        if not title or not url or not attrs.get("jid"):
            continue
        classes = _list((item.get("Classifications") or {}).get("Classification"))
        # "Sydney / Melbourne" is one value: split it so each city counts.
        locations = []
        for c in classes:
            if not isinstance(c, str):
                continue
            parts = [p.strip() for p in c.split("/")]
            if c in places or any(p in places for p in parts):
                locations.extend(p for p in parts if p)
        jobs.append(
            Job(
                id=attrs["jid"],
                title=title,
                url=url,
                locations=list(dict.fromkeys(locations)),
                country="Australia" if locations else "",
                posted_at=attrs.get("datePosted") or None,
                updated_at=attrs.get("dateUpdated") or None,
            )
        )
    return jobs


def fetch(slug: str) -> list[Job]:
    url = slug if slug.startswith("http") else f"https://{slug}"
    return parse(json.loads(get(url)))
