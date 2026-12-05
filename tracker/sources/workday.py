"""Workday career sites. Slug is "<host>/<site>", taken from the careers URL, e.g.
https://cba.wd3.myworkdayjobs.com/CommBank_Careers -> cba.wd3.myworkdayjobs.com/CommBank_Careers

Workday has no public feed, but its career sites load jobs from a JSON endpoint
(/wday/cxs/<tenant>/<site>/jobs), which is what this reads.
"""
from __future__ import annotations

import re

from ..cities import City, default_city
from ..filters import in_city_or_remote, is_design_title
from ..http import get_json, post_json
from ..models import Job

NAME = "workday"
PAGE = 20  # Workday's maximum page size
MAX_JOBS = 2000  # safety stop
MULTI_LOCATION = re.compile(r"^\d+\s+locations?$", re.I)  # the list's "2 Locations"

# Workday uses the same country facet id on every site.
AUSTRALIA_ID = "d903bb3fedad45039383f6de334ad4db"
# Add a country here when adding a city outside Australia (find its id in the "facets" of any
# Workday site's /jobs response). Without it, Workday sites are read whole for every country,
# which for big employers means many more requests.
COUNTRY_IDS = {
    "australia": AUSTRALIA_ID,
}


def _find_country_facet(facets: list, wanted_ids: set[str]) -> str | None:
    """Name of the filter that contains any of the requested country ids."""
    for f in facets:
        values = f.get("values") or []
        if any(v.get("id") in wanted_ids for v in values):
            return f.get("facetParameter")
        nested = _find_country_facet([v for v in values if "facetParameter" in v], wanted_ids)
        if nested:
            return nested
    return None


def _target_country_ids(cities: list[City]) -> list[str]:
    """Return Workday country facet ids if every active city maps to a known country id,
    otherwise empty (meaning read without a country facet filter)."""
    ids = []
    for city in cities:
        cid = COUNTRY_IDS.get(city.country.strip().lower())
        if not cid:
            return []
        if cid not in ids:
            ids.append(cid)
    return ids


def fetch(
    slug: str,
    *,
    known: dict[str, dict] | None = None,
    cities: list[City] | None = None,
) -> list[Job]:
    host, site = slug.split("/", 1)
    tenant = host.split(".")[0]
    api = f"https://{host}/wday/cxs/{tenant}/{site}"
    known = known or {}
    active_cities = cities or [default_city()]

    def search(facets: dict, offset: int) -> dict:
        return post_json(f"{api}/jobs", {"appliedFacets": facets, "limit": PAGE, "offset": offset, "searchText": ""})

    first = search({}, 0)
    wanted_ids = _target_country_ids(active_cities)
    country_facet = _find_country_facet(first.get("facets") or [], set(wanted_ids)) if wanted_ids else None
    facets = {country_facet: wanted_ids} if country_facet else {}
    # Sites with no matching country filter (e.g. MECCA) are read whole.
    page = search(facets, 0) if facets else first
    total = page.get("total") or 0  # only reliable on the first page
    inferred_country = active_cities[0].country if (country_facet and len({c.country for c in active_cities}) == 1) else ""

    postings = []
    offset = 0
    while True:
        postings.extend(page.get("jobPostings") or [])
        offset += PAGE
        if offset >= min(total, MAX_JOBS):
            break
        page = search(facets, offset)

    jobs = []
    for p in postings:
        title = (p.get("title") or "").strip()
        path = p.get("externalPath")
        if not title or not path:
            continue
        loc_text = (p.get("locationsText") or "").strip()
        job = Job(
            id=path,
            title=title,
            url=f"https://{host}/{site}{path}",
            locations=[loc_text] if loc_text else [],
            country=inferred_country,
        )
        # The list only says "2 Locations" and "Posted 4 Days Ago", so open each design
        # role to get its real locations and posting date. Reuse already-saved open roles
        # from jobs.json so we don't re-fetch the same detail page every hour.
        if is_design_title(title):
            saved = known.get(path)
            saved_locs = [l.strip() for l in ((saved or {}).get("location") or "").split(";") if l.strip()]
            # The list names the place when there's only one ("Sydney - George St"); if that's not
            # among the saved places, the role has moved, so open it again.
            moved = bool(loc_text) and not MULTI_LOCATION.match(loc_text) and loc_text not in saved_locs
            if saved and not saved.get("closed_at") and saved.get("posted_at") and not moved:
                candidate = Job(
                    id=job.id,
                    title=job.title,
                    url=saved.get("url") or job.url,
                    locations=saved_locs or job.locations,
                    remote=bool(saved.get("remote")),
                    country=saved.get("country") or job.country,
                    posted_at=saved.get("posted_at"),
                )
                if any(in_city_or_remote(candidate, city) for city in active_cities):
                    jobs.append(candidate)
                    continue
            info = (get_json(f"{api}{path}").get("jobPostingInfo") or {})
            job.locations = [info.get("location") or ""] + list(info.get("additionalLocations") or [])
            job.locations = [l for l in job.locations if l]
            job.country = ((info.get("country") or {}).get("descriptor")) or job.country
            job.remote = "remote" in (info.get("remoteType") or "").lower() and "hybrid" not in (info.get("remoteType") or "").lower()
            job.posted_at = info.get("startDate")
            job.url = info.get("externalUrl") or job.url
        jobs.append(job)
    return jobs
