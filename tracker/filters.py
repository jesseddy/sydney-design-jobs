"""Which postings count as design roles for a given city.

Title rules are city-independent; location rules come from cities.json (see tracker/cities.py).
"""
from __future__ import annotations

import re

from .cities import City, default_city
from .models import Job

# A title matching any of these is a design role (unless it's an engineering title).
DESIGN_TITLE = re.compile(
    r"""
    \bproduct\s+design
    | \bux\b | \bui\b
    | \buser\s+(experience|interface)\b
    | \b(interaction|experience|service)\s+design
    | \bdesign\s+systems?\b
    | \bcontent\s+design | \bux\s+writ
    | \b(ux|user|design)\s+research
    | \bdesign\s+(lead|manager|director|principal|ops|operations)\b
    | \b(head|director|vp|vice\s+president)\s+of\s+(product\s+)?design\b
    | \bdesign\s+engineer
    """,
    re.I | re.X,
)

# Plain "designer" (e.g. "Senior Designer, Growth") counts unless one of these is in the title.
GENERIC_DESIGNER = re.compile(r"\bdesigners?\b", re.I)
NOT_PRODUCT_DESIGN = re.compile(
    r"""\b(
    graphic | brand | marketing | creative | motion | video | illustrat\w* | packaging | print
    | instructional | learning | e-?learning | curriculum | training
    | game | level | narrative | character | environment | concept
    | sound | audio | fashion | interior | landscape | kitchen | textile | jewel\w*
    | solutions? | network | hardware | mechanical | electrical | civil | structural
    | architect\w* | technical | circuit | chip | asic | industrial
    )\b""",
    re.I | re.X,
)

# Titles that use "design" for something other than product design, e.g. "Sales Compensation
# Design Lead" or "Learning Experience Designer". These are dropped even if they match above.
NEVER_DESIGN = re.compile(
    r"\b(compensation|reward|merchandis\w*|organi[sz]ation(al)?|org|instructional|learning|e-?learning|curriculum|solutions?|network"
    r"|hardware|mechanical|electrical|civil|structural|circuit|interior|kitchen|landscape|game|level)\b",
    re.I,
)

# UI Engineer, UX Developer etc. are engineering roles; "Design Engineer" is kept.
ENGINEERING = re.compile(r"\b(engineer|engineering|developer|architect)\b", re.I)
DESIGN_ENGINEER = re.compile(r"\bdesign\s+engineer", re.I)

REMOTE = re.compile(r"\bremote\b", re.I)
UNKNOWN_LOCATION = re.compile(r"^\s*(\d+\s+locations?)?\s*$", re.I)


def is_design_title(title: str) -> bool:
    if ENGINEERING.search(title) and not DESIGN_ENGINEER.search(title):
        return False
    if NEVER_DESIGN.search(title):
        return False
    if DESIGN_TITLE.search(title):
        return True
    return bool(GENERIC_DESIGNER.search(title)) and not NOT_PRODUCT_DESIGN.search(title)


def _country_matches(job: Job, city: City) -> bool:
    """True when the feed's own country field (one, or several separated by ";") is the city's."""
    return any(part.strip().lower() in city.country_codes for part in job.country.split(";"))


def in_city_or_remote(job: Job, city: City) -> bool:
    """True when the job is in the target city, remote in the city's country, or listed at
    country level only."""
    text = " | ".join(job.locations)
    if city.city_pattern.search(text):
        return True
    in_ctry = bool(city.country_pattern.search(text)) or _country_matches(job, city)
    if not in_ctry:
        return False
    if job.remote:
        return True
    # "Remote" only counts when it's in the same location entry as the country, so
    # "Melbourne, Australia; United States | Remote" isn't read as remote in Australia.
    if any(REMOTE.search(l) and city.country_pattern.search(l) for l in job.locations):
        return True
    # Keep roles listed at country level only ("Australia", "Multiple Locations, Australia"),
    # since the city is unknown. Drop ones naming some other place (e.g. "Richmond").
    if not text.strip():
        return False  # no location at all (e.g. some Workday lists): can't tell
    leftover = city.country_level_pattern.sub(" ", text)
    return not re.search(r"\w", leftover)


def in_country(job: Job, city: City) -> bool:
    """True when any of the job's locations is in the city's country."""
    text = " | ".join(job.locations)
    state_match = bool(city.country_states_pattern and city.country_states_pattern.search(text))
    return (
        bool(city.city_pattern.search(text) or city.country_pattern.search(text) or state_match)
        or _country_matches(job, city)
    )


def location_unknown(job: Job) -> bool:
    """True when the feed gives no usable location (blank, or Workday's "3 Locations")."""
    return all(UNKNOWN_LOCATION.match(l) for l in job.locations) if job.locations else True


def is_sydney_or_remote_au(job: Job) -> bool:
    """Backwards-compatible alias for the default city (Sydney)."""
    return in_city_or_remote(job, default_city())


def in_australia(job: Job) -> bool:
    """Backwards-compatible alias for the default city's country (Australia)."""
    return in_country(job, default_city())


def matches(job: Job, city: City | None = None) -> bool:
    return is_design_title(job.title) and in_city_or_remote(job, city or default_city())
