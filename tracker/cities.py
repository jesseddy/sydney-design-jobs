"""City configuration loader for multi-city job boards.

Each city in cities.json defines its location matching rules, timezone, site URL,
output directories, and frontend display settings. Adding a new city only requires
adding an entry to cities.json — ATS feeds are still fetched once per company.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CITIES_JSON = ROOT / "cities.json"


@dataclass(frozen=True)
class City:
    id: str
    name: str
    title: str
    country: str
    country_codes: tuple[str, ...]
    country_pattern: re.Pattern[str]
    country_states_pattern: re.Pattern[str] | None
    city_pattern: re.Pattern[str]
    country_level_pattern: re.Pattern[str]
    remote_note_phrase: str
    remote_label: str
    timezone: str
    locale: str
    rss_language: str
    site_url: str
    data_dir: Path
    site_dir: Path
    count_field_prefix: str = "city"
    display: dict[str, str] = field(default_factory=dict)

    @property
    def jobs_json(self) -> Path:
        return self.data_dir / "jobs.json"

    @property
    def jobs_csv(self) -> Path:
        return self.data_dir / "jobs.csv"

    @property
    def status_json(self) -> Path:
        return self.data_dir / "status.json"

    @property
    def daily_csv(self) -> Path:
        return self.data_dir / "daily.csv"

    @property
    def daily_companies_csv(self) -> Path:
        return self.data_dir / "daily_companies.csv"

    @property
    def site_data_js(self) -> Path:
        return self.site_dir / "data.js"

    def to_frontend_dict(self, site_url: str | None = None) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "title": self.title,
            "country": self.country,
            "timezone": self.timezone,
            "locale": self.locale,
            "site_url": (site_url or self.site_url).rstrip("/"),
            "display": dict(self.display),
        }


def _compile(pattern: str | None) -> re.Pattern[str] | None:
    return re.compile(pattern, re.I) if pattern else None


def load_cities(path: Path = CITIES_JSON, root: Path = ROOT) -> tuple[list[City], str]:
    raw = json.loads(path.read_text())
    cities = []
    for item in raw["cities"]:
        cid = item["id"].strip().lower()
        data_rel = item.get("data_dir") or f"data/{cid}"
        site_rel = item.get("site_dir") or f"site/{cid}"
        cities.append(
            City(
                id=cid,
                name=item["name"],
                title=item.get("title") or f"{item['name']} Product Design Jobs",
                country=item["country"],
                country_codes=tuple(c.strip().lower() for c in item.get("country_codes", [])),
                country_pattern=re.compile(item["country_pattern"], re.I),
                country_states_pattern=_compile(item.get("country_states_pattern")),
                city_pattern=re.compile(item["city_pattern"], re.I),
                country_level_pattern=re.compile(item["country_level_pattern"], re.I),
                remote_note_phrase=(item.get("remote_note_phrase") or f"remote across {item['country']}").lower(),
                remote_label=item.get("remote_label") or f"Remote, {item['country']}",
                timezone=item["timezone"],
                locale=item.get("locale") or "en-US",
                rss_language=item.get("rss_language") or "en",
                site_url=(item.get("site_url") or "").rstrip("/"),
                data_dir=root / data_rel,
                site_dir=root / site_rel,
                count_field_prefix=item.get("count_field_prefix") or "city",
                display=dict(item.get("display") or {}),
            )
        )
    default_id = (raw.get("default") or cities[0].id).strip().lower()
    return cities, default_id


_DEFAULT_CITY: City | None = None


def default_city() -> City:
    global _DEFAULT_CITY
    if _DEFAULT_CITY is None:
        cities, default_id = load_cities()
        _DEFAULT_CITY = next((c for c in cities if c.id == default_id), cities[0])
    return _DEFAULT_CITY
