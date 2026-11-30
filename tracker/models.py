from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Job:
    """One posting as a job system reports it, before any filtering."""

    id: str  # the job system's own id for the posting
    title: str
    url: str
    locations: list[str] = field(default_factory=list)
    remote: bool = False  # True only when the feed says fully remote
    country: str = ""  # ISO code or country name, if the feed gives one
    posted_at: str | None = None  # the company's own posting date, ISO 8601
    updated_at: str | None = None  # when the company last updated the posting, if that's all the feed gives


@dataclass
class Company:
    name: str
    type: str
    careers_url: str
    system: str  # greenhouse, lever, ashby, ... or "" when not tracked yet
    slug: str
    notes: str = ""

    @property
    def tracked(self) -> bool:
        return bool(self.system)

    @property
    def remote_au(self) -> bool:
        """'remote across Australia' in the notes: the company lets people work remotely anywhere
        in Australia, even when a posting only names a city (e.g. Linktree's Melbourne roles)."""
        return "remote across australia" in self.notes.lower()

    @property
    def key(self) -> str:
        return f"{self.system}:{self.slug}"
