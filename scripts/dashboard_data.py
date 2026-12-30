#!/usr/bin/env python3
"""Fetch Cloudflare Web Analytics visits + page views into dashboard/data.json.

Requires env CLOUDFLARE_ANALYTICS_TOKEN (never logged). Stdlib only.

Usage:
  CLOUDFLARE_ANALYTICS_TOKEN=… python3 scripts/dashboard_data.py --out dashboard/data.json
  CLOUDFLARE_ANALYTICS_TOKEN=… python3 scripts/dashboard_data.py --seed-history --out dashboard/data.json
  CLOUDFLARE_ANALYTICS_TOKEN=… python3 scripts/dashboard_data.py --seed-views-opening --out dashboard/data.json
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
from typing import Any, Callable
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
GRAPHQL_URL = "https://api.cloudflare.com/client/v4/graphql"
ACCOUNT_TAG = "99c162f57189ba66f8baedb6c9d9a2ed"
MYT = ZoneInfo("Asia/Kuching")
UTC = timezone.utc

# Additive views fields do not require a schema bump; Maintainer Bot keeps
# reading visits / openingBalance unchanged at schemaVersion 2.
SCHEMA_VERSION = 2
# Daily visit/view rows that count toward Total start on this MYT day (inclusive).
DAILY_START = date(2026, 12, 3)
# Opening balances cover each site's start through this MYT day (inclusive).
OPENING_BALANCE_THROUGH = date(2026, 12, 2)
SERIES_DAYS = 30
# Nightly backfill of missing post-DAILY_START days, capped.
# Scheduled at 06:00 MYT (22:00 UTC); "yesterday" is still the previous full MYT day.
BACKFILL_CAP_DAYS = 7
# Cloudflare Adaptive can revise recent complete MYT days after the 06:00 snapshot.
# Each nightly refresh re-fetches yesterday plus the two complete MYT days before it.
REFETCH_COMPLETE_DAYS = 3
DAY_QUERY_BATCH_SIZE = 35
# Opening-views range queries: Cloudflare GraphQL adaptive windows inflate above
# ~93 days; use ≤45-day chunks (still within that cap) so totals match day-aliased sums.
OPENING_VIEWS_CHUNK_MAX_DAYS = 45

DayMetrics = dict[str, int]  # {"visits": N, "views": M}
FetchFn = Callable[
    [str, "SiteConfig", date, date, "PathSplit | None"],
    dict[str, DayMetrics],
]


# ---------------------------------------------------------------------------
# Opening balances — Maintainer Bot ledger all-time through 2026-12-02 (MYT).
# Unique visits, bot=0, Linux excluded. Change ONLY VALUES / STARTS here.
# ---------------------------------------------------------------------------
OPENING_BALANCE_VALUES: dict[str, int] = {
    "hafiy.my": 193,  # covers hafiy.my + www
    "pcds2030.com": 3226,
    "sde2030.com": 420,
    # 772 = ledger 740 through 28 Nov + 32 live 29 Nov–2 Dec (MYT).
    # Review flag: 500 of the 772 is a seed carried over from an old canvas
    # with an unknown start day (Nazirul).
    "ai.sarawak.news": 772,
}

SITE_OPENING_STARTS: dict[str, date] = {
    "hafiy.my": date(2026, 10, 17),
    "pcds2030.com": date(2026, 9, 3),
    "sde2030.com": date(2026, 8, 20),
    # Visits display / config start (ledger); 500 of 772 is a Sep 26–Oct 18
    # canvas seed — see SITE_VIEWS_OPENING_STARTS for the beacon-live day.
    "ai.sarawak.news": date(2026, 10, 19),
}

# Views openings may start on a different day than visits (ai beacon live
# 2026-09-26; visits openingBalance.start stays 2026-10-19 unchanged).
SITE_VIEWS_OPENING_STARTS: dict[str, date] = {
    "hafiy.my": date(2026, 10, 17),
    "pcds2030.com": date(2026, 9, 3),
    "sde2030.com": date(2026, 8, 20),
    "ai.sarawak.news": date(2026, 9, 26),
}

# Page-view openings: Cloudflare RUM `count` (same bot/Linux/host filters as
# visits), chunked ≤ OPENING_VIEWS_CHUNK_MAX_DAYS from each views start through
# OPENING_BALANCE_THROUGH. Filled via --seed-views-opening / workflow_dispatch.
OPENING_VIEWS_BALANCE_VALUES: dict[str, int] = {
    "hafiy.my": 210,
    "pcds2030.com": 4580,
    "sde2030.com": 470,
    # 820 = host-filtered count 2026-09-26…12-02 (includes ~510 before visits
    # display start 2026-10-19; GraphQL visits in that early window ≈ 500 seed).
    "ai.sarawak.news": 820,
}


@dataclass(frozen=True)
class OpeningBalance:
    value: int
    start: date
    through: date = OPENING_BALANCE_THROUGH


@dataclass(frozen=True)
class PathSplit:
    id: str
    name: str
    path_like: str
    tracking: bool = True


@dataclass(frozen=True)
class SiteConfig:
    id: str
    name: str
    site_tag: str
    opening: OpeningBalance
    views_opening: OpeningBalance
    hosts: tuple[str, ...] = ()
    paths: tuple[PathSplit, ...] = ()
    url: str = ""


def _opening_for(site_id: str) -> OpeningBalance:
    if site_id not in OPENING_BALANCE_VALUES or site_id not in SITE_OPENING_STARTS:
        raise KeyError(f"missing opening-balance config for {site_id}")
    return OpeningBalance(
        value=int(OPENING_BALANCE_VALUES[site_id]),
        start=SITE_OPENING_STARTS[site_id],
        through=OPENING_BALANCE_THROUGH,
    )


def _views_opening_for(site_id: str) -> OpeningBalance:
    if (
        site_id not in OPENING_VIEWS_BALANCE_VALUES
        or site_id not in SITE_VIEWS_OPENING_STARTS
    ):
        raise KeyError(f"missing views opening-balance config for {site_id}")
    return OpeningBalance(
        value=int(OPENING_VIEWS_BALANCE_VALUES[site_id]),
        start=SITE_VIEWS_OPENING_STARTS[site_id],
        through=OPENING_BALANCE_THROUGH,
    )


# Hardcoded site list — token cannot list sites. Add a site with one entry.
SITES: tuple[SiteConfig, ...] = (
    SiteConfig(
        id="hafiy.my",
        name="hafiy.my",
        site_tag="074be6411e7648d5bccddf3a976c72b6",
        opening=_opening_for("hafiy.my"),
        views_opening=_views_opening_for("hafiy.my"),
        hosts=("hafiy.my", "www.hafiy.my"),
        url="https://hafiy.my/",
    ),
    SiteConfig(
        id="pcds2030.com",
        name="pcds2030.com",
        site_tag="d9128ca2b1024d93b53724e64048e6d5",
        opening=_opening_for("pcds2030.com"),
        views_opening=_views_opening_for("pcds2030.com"),
        url="https://pcds2030.com/",
    ),
    SiteConfig(
        id="sde2030.com",
        name="sde2030.com",
        site_tag="3b62d827caf048a6afb0f7ce668f43fb",
        opening=_opening_for("sde2030.com"),
        views_opening=_views_opening_for("sde2030.com"),
        url="https://sde2030.com/",
    ),
    # Cloudflare Web Analytics RUM site "sarawak.news" (shared with
    # sarawak.news / events.sarawak.news) — always filter requestHost.
    SiteConfig(
        id="ai.sarawak.news",
        name="ai.sarawak.news",
        site_tag="d292b3d044cd454f90f5446d28f8d616",
        opening=_opening_for("ai.sarawak.news"),
        views_opening=_views_opening_for("ai.sarawak.news"),
        hosts=("ai.sarawak.news",),
        url="https://ai.sarawak.news/",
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


def plan_opening_views_chunks(
    start_day: date,
    through_day: date = OPENING_BALANCE_THROUGH,
    *,
    max_days: int = OPENING_VIEWS_CHUNK_MAX_DAYS,
) -> list[tuple[date, date]]:
    """Inclusive (start, end) chunks covering start_day..through_day."""
    if max_days < 1:
        raise ValueError("max_days must be >= 1")
    if start_day > through_day:
        return []
    chunks: list[tuple[date, date]] = []
    cursor = start_day
    while cursor <= through_day:
        end = min(cursor + timedelta(days=max_days - 1), through_day)
        chunks.append((cursor, end))
        cursor = end + timedelta(days=1)
    return chunks


def build_daily_batch_query(
    account_tag: str,
    site: SiteConfig,
    days: list[date],
    path: PathSplit | None = None,
) -> str:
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
            f"        count\n"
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


def build_range_pageviews_query(
    account_tag: str,
    site: SiteConfig,
    start_day: date,
    end_inclusive: date,
    path: PathSplit | None = None,
) -> str:
    geq, _ = myt_day_bounds(start_day)
    _, lt = myt_day_bounds(end_inclusive)
    filt = build_filter(site, geq, lt, path=path)
    return (
        "query DashboardViewsOpening {\n"
        "  viewer {\n"
        f"    accounts(filter: {{ accountTag: {gql_literal(account_tag)} }}) {{\n"
        "      rumPageloadEventsAdaptiveGroups(\n"
        "        limit: 1\n"
        f"        filter: {gql_literal(filt)}\n"
        "      ) {\n"
        "        count\n"
        "        sum { visits }\n"
        "        avg { sampleInterval }\n"
        "      }\n"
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
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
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


def extract_daily_alias_metrics(
    data: dict[str, Any], days: list[date]
) -> dict[str, DayMetrics]:
    try:
        accounts = data["viewer"]["accounts"]
    except (KeyError, TypeError) as exc:
        raise GraphQLError(f"unexpected GraphQL shape: {exc}") from None
    if not accounts:
        return {day.isoformat(): {"visits": 0, "views": 0} for day in days}
    account = accounts[0]
    if not isinstance(account, dict):
        raise GraphQLError("accounts[0] was not an object")
    out: dict[str, DayMetrics] = {}
    for day in days:
        alias = day_alias(day)
        groups = account.get(alias)
        if groups is None or not isinstance(groups, list) or not groups:
            out[day.isoformat()] = {"visits": 0, "views": 0}
            continue
        try:
            visits = groups[0]["sum"]["visits"]
            views = groups[0].get("count")
        except (KeyError, TypeError, IndexError) as exc:
            raise GraphQLError(f"unexpected {alias} group shape: {exc}") from None
        out[day.isoformat()] = {
            "visits": int(visits or 0),
            "views": int(views or 0),
        }
    return out


def extract_range_pageviews(data: dict[str, Any]) -> tuple[int, int, float]:
    try:
        accounts = data["viewer"]["accounts"]
    except (KeyError, TypeError) as exc:
        raise GraphQLError(f"unexpected GraphQL shape: {exc}") from None
    if not accounts:
        return 0, 0, 1.0
    account = accounts[0]
    if not isinstance(account, dict):
        raise GraphQLError("accounts[0] was not an object")
    groups = account.get("rumPageloadEventsAdaptiveGroups")
    if not isinstance(groups, list) or not groups:
        return 0, 0, 1.0
    group = groups[0]
    try:
        views = int(group.get("count") or 0)
        visits = int((group.get("sum") or {}).get("visits") or 0)
        sample = float((group.get("avg") or {}).get("sampleInterval") or 1)
    except (TypeError, ValueError) as exc:
        raise GraphQLError(f"unexpected range group shape: {exc}") from None
    return views, visits, sample


def fetch_daily_metrics(
    token: str,
    site: SiteConfig,
    start_day: date,
    end_day_exclusive: date,
    path: PathSplit | None = None,
) -> dict[str, DayMetrics]:
    days = iter_myt_days(start_day, end_day_exclusive)
    if not days:
        return {}
    merged: dict[str, DayMetrics] = {}
    for offset in range(0, len(days), DAY_QUERY_BATCH_SIZE):
        batch = days[offset : offset + DAY_QUERY_BATCH_SIZE]
        query = build_daily_batch_query(ACCOUNT_TAG, site, batch, path=path)
        data = graphql_request(token, query)
        merged.update(extract_daily_alias_metrics(data, batch))
    return merged


# Back-compat alias used by older tests / callers.
fetch_daily_visits = fetch_daily_metrics


def fetch_opening_views(
    token: str,
    site: SiteConfig,
    *,
    max_days: int = OPENING_VIEWS_CHUNK_MAX_DAYS,
) -> dict[str, Any]:
    """Sum page-view `count` from site start through OPENING_BALANCE_THROUGH."""
    chunks_meta: list[dict[str, Any]] = []
    total_views = 0
    for start_day, end_day in plan_opening_views_chunks(
        site.views_opening.start, site.views_opening.through, max_days=max_days
    ):
        query = build_range_pageviews_query(
            ACCOUNT_TAG, site, start_day, end_day
        )
        data = graphql_request(token, query)
        views, visits, sample = extract_range_pageviews(data)
        geq, _ = myt_day_bounds(start_day)
        _, lt = myt_day_bounds(end_day)
        chunks_meta.append(
            {
                "start": start_day.isoformat(),
                "end": end_day.isoformat(),
                "days": (end_day - start_day).days + 1,
                "geq": geq,
                "lt": lt,
                "views": views,
                "visits": visits,
                "sampleInterval": sample,
            }
        )
        total_views += views
    return {
        "site": site.id,
        "firstCloudflareDay": site.views_opening.start.isoformat(),
        "through": site.views_opening.through.isoformat(),
        "chunkMaxDays": max_days,
        "chunks": chunks_meta,
        "openingViews": total_views,
    }


def fetch_days_contiguous(
    token: str,
    site: SiteConfig,
    days: list[date],
    path: PathSplit | None = None,
    *,
    fetch_fn: FetchFn = fetch_daily_metrics,
) -> dict[str, DayMetrics]:
    if not days:
        return {}
    fresh: dict[str, DayMetrics] = {}
    run_start = days[0]
    prev = days[0]
    for day in days[1:] + [None]:  # type: ignore[list-item]
        if day is not None and day == prev + timedelta(days=1):
            prev = day
            continue
        fresh.update(fetch_fn(token, site, run_start, prev + timedelta(days=1), path))
        if day is None:
            break
        run_start = day
        prev = day
    return fresh


# --- Rows / metrics ---------------------------------------------------------


def _coerce_day_metrics(raw: Any) -> DayMetrics:
    if isinstance(raw, dict) and ("visits" in raw or "views" in raw):
        return {
            "visits": int(raw.get("visits") or 0),
            "views": int(raw.get("views") or 0),
        }
    try:
        return {"visits": int(raw or 0), "views": 0}
    except (TypeError, ValueError):
        return {"visits": 0, "views": 0}


def parse_rows(payload: dict[str, Any]) -> dict[str, dict[str, DayMetrics]]:
    """site_id → {YYYY-MM-DD → {visits, views}}."""
    by_site: dict[str, dict[str, DayMetrics]] = {site.id: {} for site in SITES}
    rows = payload.get("rows")
    if not isinstance(rows, list):
        return by_site
    for row in rows:
        if not isinstance(row, dict):
            continue
        site_id = str(row.get("site") or "")
        day = str(row.get("date") or "")
        if site_id not in by_site:
            by_site[site_id] = {}
        try:
            visits = int(row.get("visits") or 0)
        except (TypeError, ValueError):
            continue
        try:
            views = int(row["views"]) if "views" in row and row["views"] is not None else 0
        except (TypeError, ValueError):
            views = 0
        by_site[site_id][day] = {"visits": visits, "views": views}
    return by_site


def rows_for_site(
    by_site: dict[str, dict[str, DayMetrics]], site_id: str
) -> dict[str, DayMetrics]:
    return dict(sorted((by_site.get(site_id) or {}).items()))


def flatten_rows(
    by_site: dict[str, dict[str, DayMetrics]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for site_id in sorted(by_site.keys()):
        for day, metrics in sorted(by_site[site_id].items()):
            rows.append(
                {
                    "site": site_id,
                    "date": day,
                    "visits": int(metrics.get("visits") or 0),
                    "views": int(metrics.get("views") or 0),
                }
            )
    return rows


def visits_only(daily: dict[str, DayMetrics]) -> dict[str, int]:
    return {day: int(m.get("visits") or 0) for day, m in daily.items()}


def views_only(daily: dict[str, DayMetrics]) -> dict[str, int]:
    return {day: int(m.get("views") or 0) for day, m in daily.items()}


def sum_range(daily: dict[str, int], start: date, end_inclusive: date) -> int:
    total = 0
    for day in iter_myt_days(start, end_inclusive + timedelta(days=1)):
        total += int(daily.get(day.isoformat(), 0))
    return total


def _window_sum(daily: dict[str, int], today_myt: date, length: int) -> int:
    days = [
        (today_myt - timedelta(days=offset)).isoformat()
        for offset in range(length, 0, -1)
    ]
    return sum(int(daily.get(d, 0)) for d in days)


def _daily_contrib(daily: dict[str, int], yesterday: date) -> int:
    contrib = 0
    for day_key, value in daily.items():
        try:
            day = date.fromisoformat(day_key)
        except ValueError:
            continue
        if day >= DAILY_START and day <= yesterday:
            contrib += int(value)
    return contrib


def compute_site_metrics(
    site: SiteConfig,
    daily: dict[str, DayMetrics],
    today_myt: date,
) -> dict[str, Any]:
    """Total = openingBalance + sum(rows on/after DAILY_START). Pre-DAILY_START ignored."""
    yesterday = today_myt - timedelta(days=1)
    visits = visits_only(daily)
    views = views_only(daily)
    visits_contrib = _daily_contrib(visits, yesterday)
    views_contrib = _daily_contrib(views, yesterday)

    return {
        "site": site.id,
        "name": site.name,
        "url": site.url or f"https://{site.name}/",
        "openingBalance": {
            "value": int(site.opening.value),
            "start": site.opening.start.isoformat(),
            "through": site.opening.through.isoformat(),
        },
        "total": int(site.opening.value) + visits_contrib,
        "yesterday": int(visits.get(yesterday.isoformat(), 0)),
        "last7": _window_sum(visits, today_myt, 7),
        "last30": _window_sum(visits, today_myt, SERIES_DAYS),
        "views": {
            "openingBalance": {
                "value": int(site.views_opening.value),
                "start": site.views_opening.start.isoformat(),
                "through": site.views_opening.through.isoformat(),
            },
            "total": int(site.views_opening.value) + views_contrib,
            "yesterday": int(views.get(yesterday.isoformat(), 0)),
            "last7": _window_sum(views, today_myt, 7),
            "last30": _window_sum(views, today_myt, SERIES_DAYS),
        },
    }


def nightly_refetch_days(today_myt: date) -> list[date]:
    """Previous REFETCH_COMPLETE_DAYS complete MYT days, clamped to DAILY_START.

    Order is oldest first. Never includes today_myt (the incomplete current day)
    and never includes frozen pre-DAILY_START days.
    """
    yesterday = today_myt - timedelta(days=1)
    if yesterday < DAILY_START:
        return []
    start = max(
        DAILY_START,
        yesterday - timedelta(days=REFETCH_COMPLETE_DAYS - 1),
    )
    return iter_myt_days(start, today_myt)


def plan_nightly_days(
    existing_daily: dict[str, DayMetrics],
    today_myt: date,
    *,
    force_date: date | None = None,
) -> list[date]:
    """Days to fetch for nightly refresh (post-DAILY_START only).

    - Always (re)fetch the previous REFETCH_COMPLETE_DAYS complete MYT days
      (yesterday plus the two days before it), overwriting saved visits/views.
    - Backfill missing days inside a ≤ BACKFILL_CAP_DAYS window.
    - Never re-pull an already-saved day older than that 3-day window except
      an explicit --date.
    - Never touch frozen pre-DAILY_START rows.
    - A 06:00 MYT (22:00 UTC) run on day D targets D-1, D-2, and D-3 only;
      the half-open window ends at today_myt so partial day D is never fetched.
    """
    yesterday = today_myt - timedelta(days=1)
    if yesterday < DAILY_START and force_date is None:
        return []

    if force_date is not None:
        if force_date > yesterday:
            raise ValueError("cannot fetch an incomplete MYT day")
        return [force_date]

    needed: set[date] = set(nightly_refetch_days(today_myt))
    window_start = max(
        DAILY_START,
        yesterday - timedelta(days=BACKFILL_CAP_DAYS - 1),
    )
    for day in iter_myt_days(window_start, today_myt):
        if day.isoformat() not in existing_daily:
            needed.add(day)

    return sorted(d for d in needed if d >= DAILY_START)


def plan_seed_history_days(site: SiteConfig) -> list[date]:
    """Frozen pre-DAILY_START history: ~30 days through OPENING_BALANCE_THROUGH.

    Never starts before the site's opening start date.
    """
    through = OPENING_BALANCE_THROUGH
    start = max(site.opening.start, through - timedelta(days=SERIES_DAYS - 1))
    if start > through:
        return []
    return iter_myt_days(start, through + timedelta(days=1))


def build_payload_from_rows(
    by_site: dict[str, dict[str, DayMetrics]],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    now_myt = myt_now(now)
    today = now_myt.date()
    sites_out = [
        compute_site_metrics(site, rows_for_site(by_site, site.id), today)
        for site in SITES
    ]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": now_myt.isoformat(timespec="seconds"),
        "dailyStart": DAILY_START.isoformat(),
        "openingBalanceThrough": OPENING_BALANCE_THROUGH.isoformat(),
        "accountTag": ACCOUNT_TAG,
        "filters": {"bot": 0, "userAgentOS_neq": "Linux"},
        "note": (
            "Approximate unique visits and page views (Cloudflare Web Analytics / RUM); "
            "bots and Linux user-agents excluded. MYT calendar days. "
            "Total visits = openingBalance (site start through "
            f"{OPENING_BALANCE_THROUGH.isoformat()}) + sum of row visits on/after "
            f"{DAILY_START.isoformat()}. Total views = views.openingBalance + sum of "
            f"row views on/after {DAILY_START.isoformat()}. Nightly refresh overwrites "
            f"the previous {REFETCH_COMPLETE_DAYS} complete MYT days; older post-"
            f"{DAILY_START.isoformat()} rows stay frozen except missing-day backfill. "
            f"Pre-{DAILY_START.isoformat()} rows are frozen after --seed-history. "
            "Additive views fields keep schemaVersion 2."
        ),
        "sites": sites_out,
        "rows": flatten_rows(by_site),
    }


def run_refresh(
    token: str,
    existing: dict[str, Any],
    *,
    now: datetime | None = None,
    force_date: date | None = None,
    seed_history: bool = False,
    seed_views_opening: bool = False,
    fetch_fn: FetchFn = fetch_daily_metrics,
) -> dict[str, Any]:
    now_myt = myt_now(now)
    today = now_myt.date()
    by_site = parse_rows(existing)
    rows_changed = False
    opening_report: list[dict[str, Any]] = []

    if seed_views_opening:
        for site in SITES:
            report = fetch_opening_views(token, site)
            opening_report.append(report)
            # Prefer live GraphQL total when seeding; constants stay the source
            # of truth for nightly after values are committed to the script.
            live_value = int(report["openingViews"])
            if live_value != site.views_opening.value:
                # Keep SiteConfig constants as committed; warn on stderr only.
                print(
                    f"views opening for {site.id}: live={live_value} "
                    f"constant={site.views_opening.value}",
                    file=sys.stderr,
                )

    for site in SITES:
        current = rows_for_site(by_site, site.id)
        if seed_views_opening:
            # One-time: refresh views on every known row and every post-dailyStart
            # day through yesterday (visits stay untouched in the merge below).
            yesterday = today - timedelta(days=1)
            to_fetch = sorted(
                {
                    date.fromisoformat(k)
                    for k in current
                }
                | set(
                    iter_myt_days(DAILY_START, today)
                    if yesterday >= DAILY_START
                    else []
                )
            )
        elif seed_history:
            to_fetch = plan_seed_history_days(site)
            # Seed only fills missing frozen days — never overwrite existing.
            to_fetch = [d for d in to_fetch if d.isoformat() not in current]
        else:
            to_fetch = plan_nightly_days(
                current, today, force_date=force_date
            )

        refetch_days = set(nightly_refetch_days(today))
        if to_fetch:
            fresh = fetch_days_contiguous(
                token, site, to_fetch, fetch_fn=fetch_fn
            )
            for day_key, metrics in fresh.items():
                day = date.fromisoformat(day_key)
                metrics = _coerce_day_metrics(metrics)
                if seed_history and day >= DAILY_START:
                    continue  # seed-history is frozen pre-DAILY_START only
                if (
                    not seed_history
                    and not seed_views_opening
                    and day < DAILY_START
                    and force_date is None
                ):
                    continue  # nightly never writes frozen rows

                if seed_views_opening:
                    # Never change visits; only set/overwrite views.
                    before = current.get(day_key)
                    visits = (
                        int(before.get("visits") or 0)
                        if before is not None
                        else int(metrics.get("visits") or 0)
                    )
                    # For brand-new post-dailyStart rows, keep fetched visits too.
                    if before is None and day >= DAILY_START:
                        new_row = {
                            "visits": int(metrics.get("visits") or 0),
                            "views": int(metrics.get("views") or 0),
                        }
                    else:
                        new_row = {
                            "visits": visits,
                            "views": int(metrics.get("views") or 0),
                        }
                    if before != new_row:
                        current[day_key] = new_row
                        rows_changed = True
                    continue

                already = day_key in current
                if already and not seed_history:
                    # Overwrite the 3-day complete-MYT window or explicit --date
                    # (visits + views). Older saved days stay frozen.
                    allow = False
                    if force_date is not None and day == force_date:
                        allow = True
                    elif force_date is None and day in refetch_days:
                        allow = True
                    if allow:
                        new_row = {
                            "visits": int(metrics.get("visits") or 0),
                            "views": int(metrics.get("views") or 0),
                        }
                        if current[day_key] != new_row:
                            rows_changed = True
                        current[day_key] = new_row
                    # else: keep existing (older saved days stay frozen)
                else:
                    current[day_key] = {
                        "visits": int(metrics.get("visits") or 0),
                        "views": int(metrics.get("views") or 0),
                    }
                    rows_changed = True
        by_site[site.id] = dict(sorted(current.items()))

    payload = build_payload_from_rows(by_site, now=now_myt)
    if opening_report:
        payload["_viewsOpeningReport"] = opening_report  # stripped before write
    # --seed-history / --seed-views-opening no-op: do not bump generatedAt
    # when no rows changed.
    if (
        (seed_history or seed_views_opening)
        and not rows_changed
        and isinstance(existing.get("generatedAt"), str)
        and existing["generatedAt"]
    ):
        payload["generatedAt"] = existing["generatedAt"]
    return payload


def empty_payload(now: datetime | None = None) -> dict[str, Any]:
    """Schema-shaped file with opening balances and no daily rows yet."""
    return build_payload_from_rows({site.id: {} for site in SITES}, now=now)


def load_existing(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: dict[str, Any]) -> bool:
    clean = {k: v for k, v in payload.items() if not str(k).startswith("_")}
    text = json.dumps(clean, indent=2, ensure_ascii=False) + "\n"
    previous = path.read_text(encoding="utf-8") if path.is_file() else None
    if previous == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


def display_path(path: Path, root: Path = ROOT) -> str:
    """Print path relative to root when possible; otherwise absolute."""
    resolved = path if path.is_absolute() else (root / path)
    resolved = resolved.resolve()
    root_resolved = root.resolve()
    try:
        return resolved.relative_to(root_resolved).as_posix()
    except ValueError:
        return str(resolved)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "dashboard" / "data.json",
        help="output path (default: dashboard/data.json)",
    )
    parser.add_argument(
        "--init",
        "--placeholder",
        dest="init",
        action="store_true",
        help="write schema-shaped data.json with opening balances and empty rows",
    )
    parser.add_argument(
        "--seed-history",
        action="store_true",
        help=(
            "one-time: fetch frozen pre-dailyStart history (~30d through "
            f"{OPENING_BALANCE_THROUGH.isoformat()}, not before each site start)"
        ),
    )
    parser.add_argument(
        "--seed-views-opening",
        action="store_true",
        help=(
            "one-time: query page-view openings (chunked ≤ "
            f"{OPENING_VIEWS_CHUNK_MAX_DAYS}d within the 93-day GraphQL cap) "
            "and back-fill row views without changing visits"
        ),
    )
    parser.add_argument(
        "--date",
        type=str,
        help="force re-fetch one MYT date (YYYY-MM-DD), overwriting that row",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_path: Path = args.out
    if not out_path.is_absolute():
        out_path = ROOT / out_path

    if args.init:
        changed = write_json(out_path, empty_payload())
        print(
            f"Wrote init {'(changed)' if changed else '(unchanged)'} → "
            f"{display_path(out_path)}"
        )
        return 0

    force_date: date | None = None
    if args.date:
        try:
            force_date = date.fromisoformat(args.date)
        except ValueError:
            print(f"invalid --date {args.date!r}; use YYYY-MM-DD", file=sys.stderr)
            return 2

    token = os.environ.get("CLOUDFLARE_ANALYTICS_TOKEN", "").strip()
    if not token:
        print(
            "CLOUDFLARE_ANALYTICS_TOKEN is required "
            "(or pass --init).",
            file=sys.stderr,
        )
        return 2

    existing = load_existing(out_path)
    try:
        payload = run_refresh(
            token,
            existing,
            force_date=force_date,
            seed_history=bool(args.seed_history),
            seed_views_opening=bool(args.seed_views_opening),
        )
    except GraphQLError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    report = payload.pop("_viewsOpeningReport", None)
    if report:
        # Token-free summary for Actions logs / local confirmation.
        print(json.dumps({"viewsOpening": report}, indent=2, ensure_ascii=False))

    changed = write_json(out_path, payload)
    print(
        f"Wrote dashboard data {'(changed)' if changed else '(unchanged)'} → "
        f"{display_path(out_path)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
