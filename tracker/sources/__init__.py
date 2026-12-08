"""One module per job system. Each exposes NAME and fetch(slug) -> list[Job].

To add a job system: write a module like greenhouse.py and add it to the tuple below.
"""
from . import (
    ashby, atlassian, attrax, avature, bamboohr, breezy, careerspage, ehjobs, employmenthero, gem, google, greenhouse, jobadder, jobadderwidget, lever, manatal,
    oracle, phenom, rss, sitemap, smartrecruiters, successfactors, teamtailor, workable, workday,
)

SOURCES = {
    m.NAME: m.fetch
    for m in (
        greenhouse, lever, ashby, smartrecruiters, workable, teamtailor, workday, oracle, successfactors,
        avature, gem, employmenthero, ehjobs, attrax, sitemap, phenom, breezy, bamboohr, atlassian, google, careerspage, manatal, rss, jobadder, jobadderwidget,
    )
}
