#!/usr/bin/env python3
"""Fetch Cloudflare Web Analytics unique visits into dashboard/data.json.

Requires env CLOUDFLARE_ANALYTICS_TOKEN (never logged). Stdlib only.

Usage:
  CLOUDFLARE_ANALYTICS_TOKEN=… python3 scripts/dashboard_data.py --out dashboard/data.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
GRAPHQL_URL = "https://api.cloudflare.com/client/v4/graphql"
ACCOUNT_TAG = "99c162f57189ba66f8baedb6c9d9a2ed"
MYT = ZoneInfo("Asia/Kuching")
UTC = timezone.utc

# How many MYT calendar days of RUM history to pull each run (API retention is limited).
HISTORY_LOOKBACK_DAYS = 90
SERIES_DAYS = 30
# One GraphQL alias per MYT day; batch to keep sampleInterval low (wide windows inflate).
DAY_QUERY_BATCH_SIZE = 35


@dataclass(frozen=True)
class PathSplit:
    id: str
    name: str
    path_like: str
    tracking: bool = True  # False → show 0 / "tracking starts soon"


@dataclass(frozen=True)
class SiteConfig:
    id: str
    name: str
    site_tag: str
    hosts: tuple[str, ...] = ()
    paths: tuple[PathSplit, ...] = ()
    url: str = ""


# Hardcoded site list — token cannot list sites. Add a site with one entry.
SITES: tuple[SiteConfig, ...] = (
    SiteConfig(
        id="hafiy.my",
        name="hafiy.my",
        site_tag="074be6411e7648d5bccddf3a976c72b6",
        hosts=("hafiy.my", "www.hafiy.my"),
        url="https://hafiy.my/",
    ),
    SiteConfig(
        id="pcds2030.com",
        name="pcds2030.com",
        site_tag="d9128ca2b1024d93b53724e64048e6d5",
        url="https://pcds2030.com/",
    ),
    SiteConfig(
        id="sde2030.com",
        name="sde2030.com",
        site_tag="3b62d827caf048a6afb0f7ce668f43fb",
        url="https://sde2030.com/",
    ),
)

class GraphQLError(RuntimeError):
    """Raised when Cloudflare GraphQL returns errors or an unexpected shape."""


def myt_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(tz=MYT)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(MYT)


def myt_day_bounds(day: date) -> tuple[str, str]:
    """Return UTC ISO datetime_geq / datetime_lt for one MYT calendar day."""
    start_myt = datetime(day.year, day.month, day.day, tzinfo=MYT)
    end_myt = start_myt + timedelta(days=1)
    return (
        start_myt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        end_myt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def gql_literal(value: Any) -> str:
    """Serialize a Python value as a GraphQL input literal (no variables needed)."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ", ".join(gql_literal(item) for item in value) + "]"
    if isinstance(value, dict):
        inner = ", ".join(f"{key}: {gql_literal(item)}" for key, item in value.items())
        return "{ " + inner + " }"
    raise TypeError(f"unsupported GraphQL literal type: {type(value)!r}")


def build_filter(
    site: SiteConfig,
    datetime_geq: str,
    datetime_lt: str,
    path: PathSplit | None = None,
) -> dict[str, Any]:
    clauses: list[dict[str, Any]] = [
        {"datetime_geq": datetime_geq},
        {"datetime_lt": datetime_lt},
        {"siteTag": site.site_tag},
        {"bot": 0},
        {"userAgentOS_neq": "Linux"},
    ]
    if site.hosts:
        clauses.append({"requestHost_in": list(site.hosts)})
    if path is not None:
        clauses.append({"requestPath_like": path.path_like})
    return {"AND": clauses}


def day_alias(day: date) -> str:
    """GraphQL field alias for one MYT calendar day (e.g. d20261202)."""
    return f"d{day.strftime('%Y%m%d')}"


def iter_myt_days(start_day: date, end_day_exclusive: date) -> list[date]:
    if end_day_exclusive < start_day:
        raise ValueError("end_day_exclusive must be >= start_day")
    days: list[date] = []
    cursor = start_day
    while cursor < end_day_exclusive:
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


def build_daily_batch_query(
    account_tag: str,
    site: SiteConfig,
    days: list[date],
    path: PathSplit | None = None,
) -> str:
    """One aliased rumPageloadEventsAdaptiveGroups(limit:1) field per MYT day."""
    if not days:
        raise ValueError("days must be non-empty")
    if len(days) > DAY_QUERY_BATCH_SIZE:
        raise ValueError(
            f"batch has {len(days)} days; max is {DAY_QUERY_BATCH_SIZE}"
        )

    fields: list[str] = []
    for day in days:
        geq, lt = myt_day_bounds(day)
        filt = build_filter(site, geq, lt, path=path)
        alias = day_alias(day)
        fields.append(
            f"      {alias}: rumPageloadEventsAdaptiveGroups(\n"
            f"        limit: 1\n"
            f"        filter: {gql_literal(filt)}\n"
            f"      ) {{\n"
            f"        sum {{\n"
            f"          visits\n"
            f"        }}\n"
            f"      }}"
        )
    joined = "\n".join(fields)
    return (
        "query DashboardVisitsDaily {\n"
        "  viewer {\n"
        f"    accounts(filter: {{ accountTag: {gql_literal(account_tag)} }}) {{\n"
        f"{joined}\n"
        "    }\n"
        "  }\n"
        "}"
    )


def graphql_request(token: str, query: str) -> dict[str, Any]:
    body = json.dumps({"query": query}).encode("utf-8")
    request = urllib.request.Request(
        GRAPHQL_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            # Do not log request/response headers (token lives in Authorization).
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        # Never include headers (may carry Authorization). Body may still help debug.
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:  # noqa: BLE001
            detail = ""
        raise GraphQLError(f"HTTP {exc.code} from Cloudflare GraphQL: {detail}") from None
    except urllib.error.URLError as exc:
        raise GraphQLError(f"network error calling Cloudflare GraphQL: {exc.reason}") from None

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GraphQLError(f"invalid JSON from Cloudflare GraphQL: {exc}") from None

    if not isinstance(payload, dict):
        raise GraphQLError("Cloudflare GraphQL response was not an object")

    errors = payload.get("errors")
    if errors:
        # Safe summary only — no headers, no token.
        messages = []
        if isinstance(errors, list):
            for item in errors:
                if isinstance(item, dict) and "message" in item:
                    messages.append(str(item["message"]))
                else:
                    messages.append(str(item))
        else:
            messages.append(str(errors))
        raise GraphQLError("GraphQL errors: " + "; ".join(messages))

    data = payload.get("data")
    if not isinstance(data, dict):
        raise GraphQLError("Cloudflare GraphQL response missing data")
    return data


def extract_daily_alias_visits(
    data: dict[str, Any], days: list[date]
) -> dict[str, int]:
    """Parse aliased daily groups → MYT YYYY-MM-DD → visits."""
    try:
        accounts = data["viewer"]["accounts"]
    except (KeyError, TypeError) as exc:
        raise GraphQLError(f"unexpected GraphQL shape: {exc}") from None
    if not accounts:
        return {day.isoformat(): 0 for day in days}
    account = accounts[0]
    if not isinstance(account, dict):
        raise GraphQLError("accounts[0] was not an object")

    out: dict[str, int] = {}
    for day in days:
        alias = day_alias(day)
        groups = account.get(alias)
        if groups is None:
            out[day.isoformat()] = 0
            continue
        if not isinstance(groups, list):
            raise GraphQLError(f"{alias} was not a list")
        if not groups:
            out[day.isoformat()] = 0
            continue
        try:
            visits = groups[0]["sum"]["visits"]
        except (KeyError, TypeError, IndexError) as exc:
            raise GraphQLError(f"unexpected {alias} group shape: {exc}") from None
        out[day.isoformat()] = int(visits or 0)
    return out


def fetch_daily_visits(
    token: str,
    site: SiteConfig,
    start_day: date,
    end_day_exclusive: date,
    path: PathSplit | None = None,
) -> dict[str, int]:
    """Fetch visits with one aliased single-day query per MYT day (batched)."""
    days = iter_myt_days(start_day, end_day_exclusive)
    if not days:
        return {}

    merged: dict[str, int] = {}
    for offset in range(0, len(days), DAY_QUERY_BATCH_SIZE):
        batch = days[offset : offset + DAY_QUERY_BATCH_SIZE]
        query = build_daily_batch_query(ACCOUNT_TAG, site, batch, path=path)
        data = graphql_request(token, query)
        merged.update(extract_daily_alias_visits(data, batch))
    return merged


def sum_days(daily: dict[str, int], days: list[str]) -> int:
    return sum(int(daily.get(day, 0)) for day in days)


def merge_history(
    existing: dict[str, int],
    fresh: dict[str, int],
) -> dict[str, int]:
    merged = {str(k): int(v) for k, v in existing.items()}
    for day, visits in fresh.items():
        merged[day] = int(visits)
    return dict(sorted(merged.items()))


@dataclass
class SeriesResult:
    yesterday: int
    last_7_days: int
    last_30_days: int
    total: int
    total_since: str | None
    daily_30: list[dict[str, Any]]
    history: dict[str, int]
    note: str | None = None


def empty_series(note: str | None = None) -> SeriesResult:
    return SeriesResult(
        yesterday=0,
        last_7_days=0,
        last_30_days=0,
        total=0,
        total_since=None,
        daily_30=[],
        history={},
        note=note,
    )


def build_series(
    token: str,
    site: SiteConfig,
    today_myt: date,
    prior_history: dict[str, int],
    path: PathSplit | None = None,
) -> SeriesResult:
    if path is not None and not path.tracking:
        # Graceful zero state for beacons that are not live yet.
        days_30 = [
            (today_myt - timedelta(days=offset)).isoformat()
            for offset in range(SERIES_DAYS, 0, -1)
        ]
        return SeriesResult(
            yesterday=0,
            last_7_days=0,
            last_30_days=0,
            total=0,
            total_since=None,
            daily_30=[{"date": d, "visits": 0} for d in days_30],
            history={},
            note="tracking starts soon",
        )

    start_day = today_myt - timedelta(days=HISTORY_LOOKBACK_DAYS)
    fresh = fetch_daily_visits(token, site, start_day, today_myt, path=path)
    history = merge_history(prior_history, fresh)

    yesterday = (today_myt - timedelta(days=1)).isoformat()
    days_7 = [
        (today_myt - timedelta(days=offset)).isoformat() for offset in range(7, 0, -1)
    ]
    days_30 = [
        (today_myt - timedelta(days=offset)).isoformat()
        for offset in range(SERIES_DAYS, 0, -1)
    ]

    total_since = min(history.keys()) if history else None
    total = sum(history.values()) if history else 0

    return SeriesResult(
        yesterday=int(history.get(yesterday, 0)),
        last_7_days=sum_days(history, days_7),
        last_30_days=sum_days(history, days_30),
        total=total,
        total_since=total_since,
        daily_30=[{"date": d, "visits": int(history.get(d, 0))} for d in days_30],
        history=history,
        note=None,
    )


def load_existing(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def prior_site_history(existing: dict[str, Any], site_id: str) -> dict[str, int]:
    sites = existing.get("sites")
    if not isinstance(sites, list):
        return {}
    for item in sites:
        if isinstance(item, dict) and item.get("id") == site_id:
            history = item.get("history") or {}
            if isinstance(history, dict):
                out: dict[str, int] = {}
                for key, value in history.items():
                    try:
                        out[str(key)] = int(value)
                    except (TypeError, ValueError):
                        continue
                return out
    return {}


def prior_path_history(
    existing: dict[str, Any], site_id: str, path_id: str
) -> dict[str, int]:
    sites = existing.get("sites")
    if not isinstance(sites, list):
        return {}
    for item in sites:
        if not (isinstance(item, dict) and item.get("id") == site_id):
            continue
        paths = item.get("paths") or []
        if not isinstance(paths, list):
            return {}
        for path_item in paths:
            if isinstance(path_item, dict) and path_item.get("id") == path_id:
                history = path_item.get("history") or {}
                if isinstance(history, dict):
                    out: dict[str, int] = {}
                    for key, value in history.items():
                        try:
                            out[str(key)] = int(value)
                        except (TypeError, ValueError):
                            continue
                    return out
    return {}


def series_to_dict(series: SeriesResult, *, include_history: bool = True) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "yesterday": series.yesterday,
        "last_7_days": series.last_7_days,
        "last_30_days": series.last_30_days,
        "total": series.total,
        "total_since": series.total_since,
        "daily_30": series.daily_30,
    }
    if include_history:
        payload["history"] = series.history
    if series.note:
        payload["note"] = series.note
    return payload


def build_payload(token: str, existing: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    now_myt = myt_now(now)
    today = now_myt.date()
    sites_out: list[dict[str, Any]] = []

    for site in SITES:
        series = build_series(
            token,
            site,
            today,
            prior_site_history(existing, site.id),
        )
        entry: dict[str, Any] = {
            "id": site.id,
            "name": site.name,
            "url": site.url or f"https://{site.name}/",
            **series_to_dict(series),
        }
        if site.paths:
            path_entries: list[dict[str, Any]] = []
            for path in site.paths:
                path_series = build_series(
                    token,
                    site,
                    today,
                    prior_path_history(existing, site.id, path.id),
                    path=path,
                )
                path_entries.append(
                    {
                        "id": path.id,
                        "name": path.name,
                        **series_to_dict(path_series),
                    }
                )
            entry["paths"] = path_entries
        sites_out.append(entry)

    return {
        "generated_at": now_myt.isoformat(timespec="seconds"),
        "timezone": "Asia/Kuching",
        "status": "ok",
        "account_tag": ACCOUNT_TAG,
        "filters": {"bot": 0, "userAgentOS_neq": "Linux"},
        "note": (
            "Numbers are approximate Cloudflare Web Analytics (RUM) estimates; "
            "bots and Linux user-agents are excluded. Totals accumulate from "
            "per-day history kept in this file as RUM retention rolls forward."
        ),
        "sites": sites_out,
    }


def placeholder_payload(now: datetime | None = None) -> dict[str, Any]:
    now_myt = myt_now(now)
    today = now_myt.date()
    days_30 = [
        (today - timedelta(days=offset)).isoformat()
        for offset in range(SERIES_DAYS, 0, -1)
    ]
    sites_out: list[dict[str, Any]] = []
    for site in SITES:
        entry: dict[str, Any] = {
            "id": site.id,
            "name": site.name,
            "url": site.url or f"https://{site.name}/",
            "yesterday": None,
            "last_7_days": None,
            "last_30_days": None,
            "total": None,
            "total_since": None,
            "daily_30": [{"date": d, "visits": None} for d in days_30],
            "history": {},
            "note": "awaiting first data refresh",
        }
        if site.paths:
            entry["paths"] = [
                {
                    "id": path.id,
                    "name": path.name,
                    "yesterday": None,
                    "last_7_days": None,
                    "last_30_days": None,
                    "total": None,
                    "total_since": None,
                    "daily_30": [{"date": d, "visits": None} for d in days_30],
                    "history": {},
                    "note": (
                        "tracking starts soon"
                        if not path.tracking
                        else "awaiting first data refresh"
                    ),
                }
                for path in site.paths
            ]
        sites_out.append(entry)
    return {
        "generated_at": None,
        "timezone": "Asia/Kuching",
        "status": "placeholder",
        "account_tag": ACCOUNT_TAG,
        "filters": {"bot": 0, "userAgentOS_neq": "Linux"},
        "note": (
            "Placeholder skeleton — run scripts/dashboard_data.py with "
            "CLOUDFLARE_ANALYTICS_TOKEN to fill real numbers. Numbers will be "
            "approximate Cloudflare Web Analytics (RUM) estimates; bots and "
            "Linux user-agents are excluded."
        ),
        "sites": sites_out,
    }


def write_json(path: Path, payload: dict[str, Any]) -> bool:
    """Write pretty JSON. Returns True if file contents changed."""
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    previous = path.read_text(encoding="utf-8") if path.is_file() else None
    if previous == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "dashboard" / "data.json",
        help="output path (default: dashboard/data.json)",
    )
    parser.add_argument(
        "--placeholder",
        action="store_true",
        help="write skeleton data.json without calling the API",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_path: Path = args.out
    if not out_path.is_absolute():
        out_path = ROOT / out_path

    if args.placeholder:
        changed = write_json(out_path, placeholder_payload())
        print(
            f"Wrote placeholder {'(changed)' if changed else '(unchanged)'} → "
            f"{out_path.relative_to(ROOT)}"
        )
        return 0

    token = os.environ.get("CLOUDFLARE_ANALYTICS_TOKEN", "").strip()
    if not token:
        print(
            "CLOUDFLARE_ANALYTICS_TOKEN is required "
            "(or pass --placeholder for a skeleton file).",
            file=sys.stderr,
        )
        return 2

    existing = load_existing(out_path)
    try:
        payload = build_payload(token, existing)
    except GraphQLError as exc:
        # Fail loudly; do not overwrite good data with partial zeros.
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    changed = write_json(out_path, payload)
    print(
        f"Wrote dashboard data {'(changed)' if changed else '(unchanged)'} → "
        f"{out_path.relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
