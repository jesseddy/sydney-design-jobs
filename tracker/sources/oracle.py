"""Oracle Recruiting Cloud career sites (e.g. Westpac). Slug is "<host>/<site number>",
taken from the careers URL, e.g.
https://ebuu.fa.ap1.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX -> ebuu.fa.ap1.oraclecloud.com/CX

Oracle career sites load jobs from a REST endpoint (recruitingCEJobRequisitions), which is what this reads.
"""
from __future__ import annotations

from ..http import get_json
from ..models import Job

NAME = "oracle"
PAGE = 25
MAX_JOBS = 2000  # safety stop


def fetch(slug: str) -> list[Job]:
    host, site = slug.split("/", 1)
    jobs = []
    offset = 0
    while True:
        url = (
            f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
            f"?onlyData=true&expand=requisitionList.secondaryLocations"
            f"&finder=findReqs;siteNumber={site},limit={PAGE},offset={offset},sortBy=POSTING_DATES_DESC"
        )
        result = (get_json(url).get("items") or [{}])[0]
        reqs = result.get("requisitionList") or []
        for r in reqs:
            locs = [r.get("PrimaryLocation") or ""] + [
                s.get("Name", "") for s in (r.get("secondaryLocations") or [])
            ]
            jobs.append(
                Job(
                    id=str(r["Id"]),
                    title=(r.get("Title") or "").strip(),
                    url=f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{r['Id']}",
                    locations=[l for l in locs if l],
                    remote="remote" in (r.get("WorkplaceType") or "").lower() and "hybrid" not in (r.get("WorkplaceType") or "").lower(),
                    country=r.get("PrimaryLocationCountry") or "",
                    posted_at=r.get("PostedDate"),
                )
            )
        offset += PAGE
        total = result.get("TotalJobsCount") or 0
        if not reqs or offset >= min(total, MAX_JOBS):
            return jobs
