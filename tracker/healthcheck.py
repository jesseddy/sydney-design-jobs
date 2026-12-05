"""Check that the job feed has updated recently.

    python3 -m tracker.healthcheck                        # check local site/new.json (<= 3h old)
    python3 -m tracker.healthcheck --url https://.../new.json --max-age-hours 3

Exits 0 if fresh, 1 if stale or unreadable. Useful in monitoring, cron, or CI alerts.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import http

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "site" / "new.json"


def _parse_ts(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def check_freshness(checked_at: str | None, max_age_hours: float, now: datetime | None = None) -> tuple[bool, str]:
    if not checked_at:
        return False, "missing checked_at timestamp"
    now = now or datetime.now(timezone.utc)
    age_hours = (now - _parse_ts(checked_at)).total_seconds() / 3600
    if age_hours > max_age_hours:
        return False, f"STALE: last checked {age_hours:.1f}h ago ({checked_at}), limit is {max_age_hours:g}h"
    return True, f"OK: last checked {age_hours:.1f}h ago ({checked_at})"


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify the tracker updated within the allowed window.")
    ap.add_argument("--path", type=Path, default=DEFAULT_PATH, help="local new.json path")
    ap.add_argument("--url", help="remote new.json URL (overrides --path)")
    ap.add_argument("--max-age-hours", type=float, default=3.0, help="maximum allowed age in hours (default: 3)")
    args = ap.parse_args()

    try:
        data = http.get_json(args.url) if args.url else json.loads(args.path.read_text())
    except Exception as e:
        print(f"FAIL: could not read feed metadata: {e}", file=sys.stderr)
        return 1

    ok, msg = check_freshness(data.get("checked_at"), args.max_age_hours)
    print(msg, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
