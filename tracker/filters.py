"""Which postings count as Sydney design roles. Edit the word lists here to tune it."""
from __future__ import annotations

import re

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

SYDNEY = re.compile(
    r"\b(sydney|nsw|new\s+south\s+wales|parramatta|barangaroo|surry\s+hills|chatswood|macquarie\s+park)\b",
    re.I,
)
AUSTRALIA = re.compile(r"\b(australia|aus|au|anz)\b", re.I)
REMOTE = re.compile(r"\bremote\b", re.I)
COUNTRY_LEVEL_WORDS = re.compile(
    r"\b(australia|aus|au|anz|multiple\s+locations|various\s+locations|various|nationwide|national)\b",
    re.I,
)


def is_design_title(title: str) -> bool:
    if ENGINEERING.search(title) and not DESIGN_ENGINEER.search(title):
        return False
    if NEVER_DESIGN.search(title):
        return False
    if DESIGN_TITLE.search(title):
        return True
    return bool(GENERIC_DESIGNER.search(title)) and not NOT_PRODUCT_DESIGN.search(title)


def is_sydney_or_remote_au(job: Job) -> bool:
    text = " | ".join(job.locations)
    if SYDNEY.search(text):
        return True
    in_au = bool(AUSTRALIA.search(text)) or job.country.strip().lower() in ("au", "aus", "australia")
    if not in_au:
        return False
    if job.remote:
        return True
    # "Remote" only counts when it's in the same location as Australia, so
    # "Melbourne, Australia; United States | Remote" isn't read as remote in Australia.
    if any(REMOTE.search(l) and AUSTRALIA.search(l) for l in job.locations):
        return True
    # Keep roles listed at country level only ("Australia", "Multiple Locations, Australia"),
    # since the city is unknown. Drop ones naming some other place (e.g. "Richmond").
    if not text.strip():
        return False  # no location at all (e.g. some Workday lists): can't tell
    leftover = COUNTRY_LEVEL_WORDS.sub(" ", text)
    return not re.search(r"\w", leftover)


# Australian states that can't be mistaken for somewhere else (not WA, SA or ACT: WA is also
# Washington in US listings).
AU_STATE = re.compile(r"\b(nsw|vic|victoria|qld|queensland|tas|tasmania)\b", re.I)


def in_australia(job: Job) -> bool:
    """True when any of the job's locations is in Australia."""
    text = " | ".join(job.locations)
    return bool(SYDNEY.search(text) or AUSTRALIA.search(text) or AU_STATE.search(text)) \
        or job.country.strip().lower() in ("au", "aus", "australia")


UNKNOWN_LOCATION = re.compile(r"^\s*(\d+\s+locations?)?\s*$", re.I)


def location_unknown(job: Job) -> bool:
    """True when the feed gives no usable location (blank, or Workday's "3 Locations")."""
    return all(UNKNOWN_LOCATION.match(l) for l in job.locations) if job.locations else True


def matches(job: Job) -> bool:
    return is_design_title(job.title) and is_sydney_or_remote_au(job)
