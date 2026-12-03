#!/usr/bin/env python3
"""Fetch Cloudflare Web Analytics unique visits into dashboard/data.json.

Requires env CLOUDFLARE_ANALYTICS_TOKEN (never logged). Stdlib only.

Usage:
  CLOUDFLARE_ANALYTICS_TOKEN=… python3 scripts/dashboard_data.py --out dashboard/data.json
  CLOUDFLARE_ANALYTICS_TOKEN=… python3 scripts/dashboard_data.py --seed-history --out dashboard/data.json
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

SCHEMA_VERSION = 2
# Daily visit rows that count toward Total start on this MYT day (inclusive).
DAILY_START = date(2026, 12, 3)
# Opening balances cover each site's start through this MYT day (inclusive).
OPENING_BALANCE_THROUGH = date(2026, 12, 2)
SERIES_DAYS = 30
# Nightly backfill of missing post-DAILY_START days, capped.
# Scheduled at 06:00 MYT (22:00 UTC); "yesterday" is still the previous full MYT day.
BACKFILL_CAP_DAYS = 7
DAY_QUERY_BATCH_SIZE = 35

FetchFn = Callable[
    [str, "SiteConfig", date, date, "PathSplit | None"],
    dict[str, int],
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
    # Display / config start; see OPENING_BALANCE_VALUES note on canvas seed.
    "ai.sarawak.news": date(2026, 10, 19),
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


# Hardcoded site list — token cannot list sites. Add a site with one entry.
SITES: tuple[SiteConfig, ...] = (
    SiteConfig(
        id="hafiy.my",
        name="hafiy.my",
        site_tag="074be6411e7648d5bccddf3a976c72b6",
        opening=_opening_for("hafiy.my"),
        hosts=("hafiy.my", "www.hafiy.my"),
        url="https://hafiy.my/",
    ),
    SiteConfig(
        id="pcds2030.com",
        name="pcds2030.com",
        site_tag="d9128ca2b1024d93b53724e64048e6d5",
        opening=_opening_for("pcds2030.com"),
        url="https://pcds2030.com/",
    ),
    SiteConfig(
        id="sde2030.com",
        name="sde2030.com",
        site_tag="3b62d827caf048a6afb0f7ce668f43fb",
        opening=_opening_for("sde2030.com"),
        url="https://sde2030.com/",
    ),
    # Cloudflare Web Analytics RUM site "sarawak.news" (shared with
    # sarawak.news / events.sarawak.news) — always filter requestHost.
    SiteConfig(
        id="ai.sarawak.news",
        name="ai.sarawak.news",
        site_tag="d292b3d044cd454f90f5446d28f8d616",
        opening=_opening_for("ai.sarawak.news"),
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


def extract_daily_alias_visits(
    data: dict[str, Any], days: list[date]
) -> dict[str, int]:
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
        if groups is None or not isinstance(groups, list) or not groups:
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


def fetch_days_contiguous(
    token: str,
    site: SiteConfig,
    days: list[date],
    path: PathSplit | None = None,
    *,
    fetch_fn: FetchFn = fetch_daily_visits,
) -> dict[str, int]:
    if not days:
        return {}
    fresh: dict[str, int] = {}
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


def parse_rows(payload: dict[str, Any]) -> dict[str, dict[str, int]]:
    """site_id → {YYYY-MM-DD → visits}."""
    by_site: dict[str, dict[str, int]] = {site.id: {} for site in SITES}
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
            by_site[site_id][day] = int(row.get("visits") or 0)
        except (TypeError, ValueError):
            continue
    return by_site


def rows_for_site(by_site: dict[str, dict[str, int]], site_id: str) -> dict[str, int]:
    return dict(sorted((by_site.get(site_id) or {}).items()))


def flatten_rows(by_site: dict[str, dict[str, int]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for site_id in sorted(by_site.keys()):
        for day, visits in sorted(by_site[site_id].items()):
            rows.append({"site": site_id, "date": day, "visits": int(visits)})
    return rows


def sum_range(daily: dict[str, int], start: date, end_inclusive: date) -> int:
    total = 0
    for day in iter_myt_days(start, end_inclusive + timedelta(days=1)):
        total += int(daily.get(day.isoformat(), 0))
    return total


def compute_site_metrics(
    site: SiteConfig,
    daily: dict[str, int],
    today_myt: date,
) -> dict[str, Any]:
    """Total = openingBalance + sum(rows on/after DAILY_START). Pre-DAILY_START ignored."""
    yesterday = today_myt - timedelta(days=1)
    daily_contrib = 0
    for day_key, visits in daily.items():
        try:
            day = date.fromisoformat(day_key)
        except ValueError:
            continue
        if day >= DAILY_START and day <= yesterday:
            daily_contrib += int(visits)

    days_7 = [
        (today_myt - timedelta(days=offset)).isoformat() for offset in range(7, 0, -1)
    ]
    days_30 = [
        (today_myt - timedelta(days=offset)).isoformat()
        for offset in range(SERIES_DAYS, 0, -1)
    ]

    return {
        "site": site.id,
        "name": site.name,
        "url": site.url or f"https://{site.name}/",
        "openingBalance": {
            "value": int(site.opening.value),
            "start": site.opening.start.isoformat(),
            "through": site.opening.through.isoformat(),
        },
        "total": int(site.opening.value) + daily_contrib,
        "yesterday": int(daily.get(yesterday.isoformat(), 0)),
        "last7": sum(int(daily.get(d, 0)) for d in days_7),
        "last30": sum(int(daily.get(d, 0)) for d in days_30),
    }


def plan_nightly_days(
    existing_daily: dict[str, int],
    today_myt: date,
    *,
    force_date: date | None = None,
) -> list[date]:
    """Days to fetch for nightly refresh (post-DAILY_START only).

    - Always (re)fetch the MYT day that just ended (idempotent overwrite).
    - Backfill missing days inside a ≤ BACKFILL_CAP_DAYS window.
    - Never re-pull an already-saved day except yesterday or --date.
    - Never touch frozen pre-DAILY_START rows.
    - A 06:00 MYT (22:00 UTC) run on day D still targets D-1 only; the
      half-open window ends at today_myt so partial day D is never fetched.
    """
    yesterday = today_myt - timedelta(days=1)
    if yesterday < DAILY_START and force_date is None:
        return []

    if force_date is not None:
        if force_date > yesterday:
            raise ValueError("cannot fetch an incomplete MYT day")
        return [force_date]

    needed: set[date] = set()
    window_start = max(
        DAILY_START,
        yesterday - timedelta(days=BACKFILL_CAP_DAYS - 1),
    )
    for day in iter_myt_days(window_start, today_myt):
        key = day.isoformat()
        if day == yesterday:
            needed.add(day)
        elif key not in existing_daily:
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
    by_site: dict[str, dict[str, int]],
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
            "Approximate unique visits (Cloudflare Web Analytics / RUM); "
            "bots and Linux user-agents excluded. MYT calendar days. "
            "Total = openingBalance (site start through "
            f"{OPENING_BALANCE_THROUGH.isoformat()}) + sum of rows on/after "
            f"{DAILY_START.isoformat()}. Rows only grow; pre-"
            f"{DAILY_START.isoformat()} rows are frozen after --seed-history."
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
    fetch_fn: FetchFn = fetch_daily_visits,
) -> dict[str, Any]:
    now_myt = myt_now(now)
    today = now_myt.date()
    by_site = parse_rows(existing)
    rows_changed = False

    for site in SITES:
        current = rows_for_site(by_site, site.id)
        if seed_history:
            to_fetch = plan_seed_history_days(site)
            # Seed only fills missing frozen days — never overwrite existing.
            to_fetch = [d for d in to_fetch if d.isoformat() not in current]
        else:
            to_fetch = plan_nightly_days(
                current, today, force_date=force_date
            )

        if to_fetch:
            fresh = fetch_days_contiguous(
                token, site, to_fetch, fetch_fn=fetch_fn
            )
            for day_key, visits in fresh.items():
                day = date.fromisoformat(day_key)
                if seed_history and day >= DAILY_START:
                    continue  # seed-history is frozen pre-DAILY_START only
                if (
                    not seed_history
                    and day < DAILY_START
                    and force_date is None
                ):
                    continue  # nightly never writes frozen rows
                already = day_key in current
                if already and not seed_history:
                    # Overwrite only yesterday or explicit --date.
                    if force_date is not None and day == force_date:
                        if current[day_key] != int(visits):
                            rows_changed = True
                        current[day_key] = int(visits)
                    elif force_date is None and day == today - timedelta(days=1):
                        if current[day_key] != int(visits):
                            rows_changed = True
                        current[day_key] = int(visits)
                    # else: keep existing (never re-pull saved)
                else:
                    current[day_key] = int(visits)
                    rows_changed = True
        by_site[site.id] = dict(sorted(current.items()))

    payload = build_payload_from_rows(by_site, now=now_myt)
    # --seed-history no-op: do not bump generatedAt when no rows changed.
    if (
        seed_history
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
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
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
        )
    except GraphQLError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    changed = write_json(out_path, payload)
    print(
        f"Wrote dashboard data {'(changed)' if changed else '(unchanged)'} → "
        f"{display_path(out_path)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
