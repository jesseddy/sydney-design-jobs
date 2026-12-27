from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .cities import City

_CITIES_NOTE = re.compile(r"\bcities\s*:\s*([a-z0-9_,\s-]+?)(?:;|\||$)", re.I)


@dataclass
class Job:
    """One posting as a job system reports it, before any filtering."""

    id: str  # the job system's own id for the posting
    title: str
    url: str
    locations: list[str] = field(default_factory=list)
    remote: bool = False  # True only when the feed says fully remote
    country: str = ""  # ISO code or country name, if the feed gives one ("; " between several)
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
    def left_out_of_share(self) -> bool:
        """True when the notes say "leave out of share": mostly shop, restaurant or other frontline
        jobs, which would swamp design's share of all roles. Its design roles still list as normal."""
        return "leave out of share" in self.notes.lower()

    def remote_in(self, city: City) -> bool:
        """True when the company's notes mark it as remote across the city's country."""
        return bool(city.remote_note_phrase) and city.remote_note_phrase in self.notes.lower()

    @property
    def cities_scope(self) -> frozenset[str] | None:
        """Optional 'cities: sydney, melbourne' tag in notes restricting which boards list this
        company (useful for location-specific slugs like Google (Sydney)). None means all cities."""
        m = _CITIES_NOTE.search(self.notes)
        if not m:
            return None
        ids = {part.strip().lower() for part in m.group(1).split(",") if part.strip()}
        return frozenset(ids) if ids else None

    def applies_to(self, city: City) -> bool:
        scope = self.cities_scope
        return scope is None or city.id in scope

    @property
    def key(self) -> str:
        return f"{self.system}:{self.slug}"
