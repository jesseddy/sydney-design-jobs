"""Render a city's index.html from the root site/index.html template.

Used automatically for non-default cities (e.g. site/melbourne/index.html) so adding a new
city in cities.json produces a ready-to-serve static board sharing the root images and fonts.
The root site/index.html itself is never overwritten.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from .cities import City, ROOT, default_city
from .feeds import site_url_for

TEMPLATE = ROOT / "site" / "index.html"


def render_city_html(template_html: str, city: City, asset_prefix: str = "") -> str:
    """Adapt the base Sydney template HTML for another city."""
    site_url = site_url_for(city).rstrip("/") + "/"
    base_url = site_url_for(default_city()).rstrip("/") + "/"
    html = template_html

    # Point the page's own address (canonical, og:url, JSON-LD) at the city's board. Images and
    # fonts stay in the root site folder, so absolute links to them (e.g. og:image) still point
    # there: put them back after the swap.
    if base_url != "/" and site_url != "/" and site_url != base_url:
        html = html.replace(base_url, site_url)
        for folder in ("images/", "fonts/"):
            html = html.replace(site_url + folder, base_url + folder)
    html = html.replace("Sydney Product Design Jobs", city.title)
    html = html.replace("Sydney product design jobs", f"{city.name} product design jobs")
    html = html.replace("roles in Sydney", f"roles in {city.name}")
    html = html.replace("Open Sydney roles", f"Open {city.name} roles")
    html = html.replace("overall hiring in Sydney", f"overall hiring in {city.name}")
    html = html.replace("Sydney’s design job market", f"{city.name}’s design job market")
    html = html.replace("en_AU", city.locale.replace("-", "_"))
    html = html.replace('"inLanguage": "en-AU"', f'"inLanguage": "{city.locale}"')

    # Rewrite relative asset paths (images/, fonts/, tune.js) when a city lives in a subdirectory
    # like site/melbourne/ so assets are shared rather than duplicated.
    if asset_prefix:
        html = re.sub(r'(href|src)="(images/|fonts/)', rf'\1="{asset_prefix}\2', html)
        html = html.replace('url("fonts/', f'url("{asset_prefix}fonts/')
        html = html.replace('tune.src = "tune.js"', f'tune.src = "{asset_prefix}tune.js"')
    return html


def ensure_city_site(city: City, template_path: Path | None = None) -> Path | None:
    """Write index.html for a non-default city directory. Returns path written, or None if skipped."""
    template_path = template_path or TEMPLATE
    if not template_path.exists():
        return None
    target = city.site_dir / "index.html"
    if target.resolve() == template_path.resolve():
        return None  # never overwrite the canonical template
    city.site_dir.mkdir(parents=True, exist_ok=True)
    rel = os.path.relpath(template_path.parent, city.site_dir)
    prefix = "" if rel in ("", ".") else rel.replace("\\", "/").rstrip("/") + "/"
    target.write_text(render_city_html(template_path.read_text(), city, asset_prefix=prefix))
    return target
