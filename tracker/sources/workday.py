"""Workday career sites. Slug is "<host>/<site>", taken from the careers URL, e.g.
https://cba.wd3.myworkdayjobs.com/CommBank_Careers -> cba.wd3.myworkdayjobs.com/CommBank_Careers

Workday has no public feed, but its career sites load jobs from a JSON endpoint
(/wday/cxs/<tenant>/<site>/jobs), which is what this reads.
"""
from __future__ import annotations

from ..filters import is_design_title
from ..http import get_json, post_json
from ..models import Job

NAME = "workday"
PAGE = 20  # Workday's maximum page size
MAX_JOBS = 2000  # safety stop

# Workday uses the same id for each country on every site.
AUSTRALIA_ID = "d903bb3fedad45039383f6de334ad4db"


def _find_country_facet(facets: list) -> str | None:
    """Name of the filter that has Australia as an option (it's named differently per site)."""
    for f in facets:
        values = f.get("values") or []
        if any(v.get("id") == AUSTRALIA_ID for v in values):
            return f.get("facetParameter")
        nested = _find_country_facet([v for v in values if "facetParameter" in v])
        if nested:
            return nested
    return None


def fetch(slug: str) -> list[Job]:
    host, site = slug.split("/", 1)
    tenant = host.split(".")[0]
    api = f"https://{host}/wday/cxs/{tenant}/{site}"

    def search(facets: dict, offset: int) -> dict:
        return post_json(f"{api}/jobs", {"appliedFacets": facets, "limit": PAGE, "offset": offset, "searchText": ""})

    first = search({}, 0)
    country_facet = _find_country_facet(first.get("facets") or [])
    facets = {country_facet: [AUSTRALIA_ID]} if country_facet else {}
    # Sites with no country filter (e.g. MECCA) are all-Australia already, so read them whole.
    page = search(facets, 0) if facets else first
    total = page.get("total") or 0  # only reliable on the first page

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
        job = Job(
            id=path,
            title=title,
            url=f"https://{host}/{site}{path}",
            locations=[p.get("locationsText") or ""],
            country="Australia" if country_facet else "",
        )
        # The list only says "2 Locations" and "Posted 4 Days Ago", so open each design
        # role to get its real locations and posting date. Other roles are skipped.
        if is_design_title(title):
            info = (get_json(f"{api}{path}").get("jobPostingInfo") or {})
            job.locations = [info.get("location") or ""] + list(info.get("additionalLocations") or [])
            job.locations = [l for l in job.locations if l]
            job.country = ((info.get("country") or {}).get("descriptor")) or job.country
            job.remote = "remote" in (info.get("remoteType") or "").lower() and "hybrid" not in (info.get("remoteType") or "").lower()
            job.posted_at = info.get("startDate")
            job.url = info.get("externalUrl") or job.url
        jobs.append(job)
    return jobs
