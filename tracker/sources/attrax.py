"""Attrax career sites (now part of SmartRecruiters), e.g. Endeavour Group.
Slug is the careers site host, e.g. endeavourgroupcareers.com.au

Same approach as the general sitemap module (sitemap.py): kept under its own name so existing
saved roles for these companies keep their ids.
"""
from __future__ import annotations

from .sitemap import fetch as _fetch

NAME = "attrax"


def fetch(slug: str):
    return _fetch(slug)
