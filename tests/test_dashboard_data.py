#!/usr/bin/env python3
"""Unit tests for dashboard Cloudflare query building and opening balances."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dashboard_data as dd  # noqa: E402

MYT = ZoneInfo("Asia/Kuching")


def _fake_fetch_constant(value: int = 5, views: int | None = None):
    view_value = value if views is None else views

    def fake_fetch(token, site, start, end, path=None):
        out = {}
        day = start
        while day < end:
            out[day.isoformat()] = {"visits": value, "views": view_value}
            day += timedelta(days=1)
        return out

    return fake_fetch


class DashboardQueryBuilderTests(unittest.TestCase):
    def test_myt_day_bounds_are_utc_1600z(self) -> None:
        geq, lt = dd.myt_day_bounds(date(2026, 12, 2))
        self.assertEqual(geq, "2026-12-01T16:00:00Z")
        self.assertEqual(lt, "2026-12-02T16:00:00Z")

    def test_daily_batch_query_emits_one_filter_per_myt_day(self) -> None:
        site = dd.SITES[0]
        days = [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
        query = dd.build_daily_batch_query(dd.ACCOUNT_TAG, site, days)

        for day in days:
            alias = dd.day_alias(day)
            self.assertIn(f"{alias}: rumPageloadEventsAdaptiveGroups(", query)
            geq, lt = dd.myt_day_bounds(day)
            self.assertIn(f'datetime_geq: "{geq}"', query)
            self.assertIn(f'datetime_lt: "{lt}"', query)

        self.assertEqual(query.count("rumPageloadEventsAdaptiveGroups("), 3)
        self.assertEqual(len(__import__("re").findall(r"\bbot: 0\b", query)), 3)
        self.assertIn('requestHost_in: ["hafiy.my", "www.hafiy.my"]', query)
        self.assertNotIn("datetimeHour", query)
        self.assertIn("count", query)
        self.assertIn("visits", query)


class OpeningBalanceConfigTests(unittest.TestCase):
    def test_each_site_opening_start_is_honoured(self) -> None:
        expected = {
            "hafiy.my": date(2026, 10, 17),
            "pcds2030.com": date(2026, 9, 3),
            "sde2030.com": date(2026, 8, 20),
            "ai.sarawak.news": date(2026, 10, 19),
        }
        self.assertEqual(set(expected), {s.id for s in dd.SITES})
        for site in dd.SITES:
            with self.subTest(site=site.id):
                self.assertEqual(site.opening.start, expected[site.id])
                self.assertEqual(site.opening.through, dd.OPENING_BALANCE_THROUGH)
                self.assertEqual(
                    site.opening.value, dd.OPENING_BALANCE_VALUES[site.id]
                )
                # Seed history must never start before this site's opening start.
                seed_days = dd.plan_seed_history_days(site)
                self.assertTrue(seed_days)
                self.assertGreaterEqual(seed_days[0], site.opening.start)
                self.assertEqual(seed_days[-1], dd.OPENING_BALANCE_THROUGH)
                self.assertLess(seed_days[-1], dd.DAILY_START)

    def test_opening_balance_values_match_maintainer_bot(self) -> None:
        self.assertEqual(dd.OPENING_BALANCE_VALUES["hafiy.my"], 193)
        self.assertEqual(dd.OPENING_BALANCE_VALUES["pcds2030.com"], 3226)
        self.assertEqual(dd.OPENING_BALANCE_VALUES["sde2030.com"], 420)
        self.assertEqual(dd.OPENING_BALANCE_VALUES["ai.sarawak.news"], 772)

    def test_opening_views_balance_values(self) -> None:
        self.assertEqual(dd.OPENING_VIEWS_BALANCE_VALUES["hafiy.my"], 210)
        self.assertEqual(dd.OPENING_VIEWS_BALANCE_VALUES["pcds2030.com"], 4580)
        self.assertEqual(dd.OPENING_VIEWS_BALANCE_VALUES["sde2030.com"], 470)
        self.assertEqual(dd.OPENING_VIEWS_BALANCE_VALUES["ai.sarawak.news"], 820)
        self.assertLessEqual(dd.OPENING_VIEWS_CHUNK_MAX_DAYS, 93)

    def test_views_opening_starts(self) -> None:
        # hafiy / pcds / sde match visits starts; ai views start at beacon-live day.
        self.assertEqual(dd.SITE_VIEWS_OPENING_STARTS["hafiy.my"], date(2026, 10, 17))
        self.assertEqual(dd.SITE_VIEWS_OPENING_STARTS["pcds2030.com"], date(2026, 9, 3))
        self.assertEqual(dd.SITE_VIEWS_OPENING_STARTS["sde2030.com"], date(2026, 8, 20))
        self.assertEqual(dd.SITE_VIEWS_OPENING_STARTS["ai.sarawak.news"], date(2026, 9, 26))
        self.assertEqual(dd.SITE_OPENING_STARTS["ai.sarawak.news"], date(2026, 10, 19))
        ai = next(s for s in dd.SITES if s.id == "ai.sarawak.news")
        self.assertEqual(ai.views_opening.start, date(2026, 9, 26))
        self.assertEqual(ai.views_opening.value, 820)
        self.assertEqual(ai.opening.start, date(2026, 10, 19))
        self.assertEqual(ai.opening.value, 772)

    def test_opening_views_chunks_cover_start_through(self) -> None:
        chunks = dd.plan_opening_views_chunks(
            date(2026, 8, 20), date(2026, 12, 2), max_days=45
        )
        self.assertEqual(chunks[0][0], date(2026, 8, 20))
        self.assertEqual(chunks[-1][1], date(2026, 12, 2))
        for start, end in chunks:
            self.assertLessEqual((end - start).days + 1, 45)

    def test_ai_sarawak_filters_shared_rum_site_by_host(self) -> None:
        site = next(s for s in dd.SITES if s.id == "ai.sarawak.news")
        self.assertEqual(site.site_tag, "d292b3d044cd454f90f5446d28f8d616")
        self.assertEqual(site.hosts, ("ai.sarawak.news",))
        query = dd.build_daily_batch_query(
            dd.ACCOUNT_TAG, site, [date(2026, 12, 2)]
        )
        self.assertIn('requestHost_in: ["ai.sarawak.news"]', query)
        self.assertIn(f'siteTag: "{site.site_tag}"', query)

    def test_opening_balances_have_no_note_field(self) -> None:
        self.assertNotIn("note", dd.OpeningBalance.__dataclass_fields__)
        for site in dd.SITES:
            with self.subTest(site=site.id):
                metrics = dd.compute_site_metrics(site, {}, date(2026, 12, 3))
                self.assertNotIn("note", metrics)
                self.assertNotIn("note", metrics["openingBalance"])


class MetricsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.site = dd.SITES[0]  # hafiy.my, opening 193 from 2026-10-17
        self.today = date(2026, 12, 4)  # after first nightly day
        self.now = datetime(2026, 12, 4, 0, 5, tzinfo=MYT)

    def test_total_is_opening_plus_rows_from_daily_start(self) -> None:
        daily = {
            "2026-12-01": {"visits": 99, "views": 120},  # frozen / pre-daily
            "2026-12-02": {"visits": 88, "views": 90},  # through day
            "2026-12-03": {"visits": 7, "views": 11},  # counts
        }
        metrics = dd.compute_site_metrics(self.site, daily, self.today)
        self.assertEqual(metrics["openingBalance"]["value"], 193)
        self.assertEqual(metrics["openingBalance"]["start"], "2026-10-17")
        self.assertEqual(metrics["openingBalance"]["through"], "2026-12-02")
        self.assertNotIn("note", metrics["openingBalance"])
        self.assertEqual(metrics["total"], 193 + 7)
        self.assertEqual(metrics["yesterday"], 7)
        self.assertEqual(metrics["views"]["openingBalance"]["value"], 210)
        self.assertEqual(metrics["views"]["total"], 210 + 11)
        self.assertEqual(metrics["views"]["yesterday"], 11)

    def test_until_first_nightly_total_equals_opening(self) -> None:
        # On 2026-12-03 before any Dec-3 row exists, Total = opening only.
        metrics = dd.compute_site_metrics(self.site, {}, date(2026, 12, 3))
        self.assertEqual(metrics["total"], 193)
        self.assertEqual(metrics["yesterday"], 0)


class NightlyPlanTests(unittest.TestCase):
    def test_nightly_fetches_yesterday_and_missing_gaps(self) -> None:
        today = date(2026, 12, 10)
        # 7-day missing-gap window is 2026-12-03 .. 2026-12-09.
        # 3-day overwrite window is 2026-12-07 .. 2026-12-09.
        existing = {
            "2026-11-20": {"visits": 1, "views": 1},  # frozen — never re-fetched
            "2026-12-03": {"visits": 2, "views": 2},
            # gap 2026-12-04 inside window
            "2026-12-05": {"visits": 3, "views": 3},
            "2026-12-07": {"visits": 4, "views": 4},  # saved, inside 3-day window
            "2026-12-08": {"visits": 4, "views": 4},
        }
        planned = dd.plan_nightly_days(existing, today)
        keys = {d.isoformat() for d in planned}
        self.assertIn("2026-12-09", keys)  # just-ended day
        self.assertIn("2026-12-08", keys)  # saved, still re-fetched
        self.assertIn("2026-12-07", keys)
        self.assertIn("2026-12-04", keys)  # missing gap inside 7d window
        self.assertIn("2026-12-06", keys)
        self.assertNotIn("2026-11-20", keys)
        self.assertNotIn("2026-12-03", keys)  # already saved, older than 3-day window
        self.assertNotIn("2026-12-05", keys)

    def test_nightly_refetch_window_is_three_complete_myt_days(self) -> None:
        today = date(2026, 12, 30)
        self.assertEqual(
            dd.nightly_refetch_days(today),
            [date(2026, 12, 27), date(2026, 12, 28), date(2026, 12, 29)],
        )
        # First nightly after dailyStart clamps the window; pre-dailyStart stays frozen.
        self.assertEqual(dd.nightly_refetch_days(date(2026, 12, 4)), [date(2026, 12, 3)])
        self.assertEqual(dd.nightly_refetch_days(date(2026, 12, 3)), [])

    def test_nightly_before_daily_start_is_empty(self) -> None:
        planned = dd.plan_nightly_days({}, date(2026, 12, 2))
        self.assertEqual(planned, [])

    def test_force_date_overrides(self) -> None:
        planned = dd.plan_nightly_days(
            {"2026-12-03": {"visits": 1, "views": 1}},
            date(2026, 12, 10),
            force_date=date(2026, 12, 3),
        )
        self.assertEqual(planned, [date(2026, 12, 3)])

    def test_backfill_cap_limits_how_far_back(self) -> None:
        today = date(2026, 12, 20)
        # No post-DAILY_START rows — would want everything since DAILY_START,
        # but cap keeps it near yesterday.
        planned = dd.plan_nightly_days({}, today)
        self.assertTrue(planned)
        self.assertEqual(planned[-1], date(2026, 12, 19))
        earliest = planned[0]
        self.assertGreaterEqual(
            earliest, date(2026, 12, 19) - timedelta(days=dd.BACKFILL_CAP_DAYS - 1)
        )
        self.assertGreaterEqual(earliest, dd.DAILY_START)

    def test_2200_utc_run_saves_previous_full_myt_day_only(self) -> None:
        # cron "0 22 * * *" = 22:00 UTC = 06:00 MYT on calendar day D.
        # Must persist D-1 (00:00–23:59 MYT), never partial day D.
        now_utc = datetime(2026, 12, 3, 22, 0, tzinfo=timezone.utc)
        now_myt = dd.myt_now(now_utc)
        self.assertEqual(now_myt.date(), date(2026, 12, 4))
        self.assertEqual(now_myt.hour, 6)

        planned = dd.plan_nightly_days({}, now_myt.date())
        self.assertEqual(planned[-1], date(2026, 12, 3))
        self.assertNotIn(date(2026, 12, 4), planned)
        self.assertNotIn(date(2026, 12, 2), planned)
        self.assertNotIn(date(2026, 12, 1), planned)

        payload = dd.run_refresh(
            "tok",
            {},
            now=now_utc,
            fetch_fn=_fake_fetch_constant(5),
        )
        by_site = dd.parse_rows(payload)
        hafiy = by_site["hafiy.my"]
        self.assertEqual(hafiy.get("2026-12-03"), {"visits": 5, "views": 5})
        self.assertNotIn("2026-12-04", hafiy)
        metrics = next(s for s in payload["sites"] if s["site"] == "hafiy.my")
        self.assertEqual(metrics["yesterday"], 5)
        self.assertEqual(metrics["views"]["yesterday"], 5)


class SeedHistoryTests(unittest.TestCase):
    def test_seed_respects_site_start_floor(self) -> None:
        # ~30d window ending OPENING_BALANCE_THROUGH, never before site start.
        hafiy = next(s for s in dd.SITES if s.id == "hafiy.my")
        days = dd.plan_seed_history_days(hafiy)
        expected_start = max(
            hafiy.opening.start,
            dd.OPENING_BALANCE_THROUGH - timedelta(days=dd.SERIES_DAYS - 1),
        )
        self.assertEqual(days[0], expected_start)
        self.assertEqual(days[-1], date(2026, 12, 2))
        self.assertGreaterEqual(days[0], hafiy.opening.start)

    def test_seed_history_fills_missing_only_and_freezes(self) -> None:
        def fake_fetch(token, site, start, end, path=None):
            out = {}
            day = start
            while day < end:
                out[day.isoformat()] = {"visits": 3, "views": 4}
                day += timedelta(days=1)
            return out

        existing = {
            "rows": [
                {"site": "hafiy.my", "date": "2026-11-15", "visits": 9},
            ]
        }
        payload = dd.run_refresh(
            "tok",
            existing,
            now=datetime(2026, 12, 3, 12, 0, tzinfo=MYT),
            seed_history=True,
            fetch_fn=fake_fetch,
        )
        by_site = dd.parse_rows(payload)
        hafiy = by_site["hafiy.my"]
        # Existing frozen day kept (not overwritten).
        self.assertEqual(hafiy["2026-11-15"]["visits"], 9)
        # Other seed days inside the ~30d window filled.
        self.assertEqual(hafiy["2026-11-16"]["visits"], 3)
        self.assertEqual(hafiy["2026-11-16"]["views"], 4)
        self.assertEqual(hafiy["2026-12-02"]["visits"], 3)
        # Never writes on/after DAILY_START during seed-history.
        self.assertNotIn("2026-12-03", hafiy)

    def test_seed_does_not_start_before_site_opening(self) -> None:
        for site in dd.SITES:
            with self.subTest(site=site.id):
                days = dd.plan_seed_history_days(site)
                self.assertGreaterEqual(days[0], site.opening.start)

    def test_seed_clamps_to_late_opening_start(self) -> None:
        late = dd.SiteConfig(
            id="late.test",
            name="late.test",
            site_tag="x",
            opening=dd.OpeningBalance(
                value=1,
                start=date(2026, 11, 20),
                through=dd.OPENING_BALANCE_THROUGH,
            ),
            views_opening=dd.OpeningBalance(
                value=2,
                start=date(2026, 11, 20),
                through=dd.OPENING_BALANCE_THROUGH,
            ),
        )
        days = dd.plan_seed_history_days(late)
        self.assertEqual(days[0], date(2026, 11, 20))
        self.assertEqual(days[-1], date(2026, 12, 2))

    def test_seed_noop_preserves_generated_at(self) -> None:
        def boom(token, site, start, end, path=None):
            raise AssertionError("seed no-op must not fetch")

        # Fully seeded ~30d window for every site.
        rows = []
        for site in dd.SITES:
            for day in dd.plan_seed_history_days(site):
                rows.append(
                    {
                        "site": site.id,
                        "date": day.isoformat(),
                        "visits": 1,
                        "views": 2,
                    }
                )
        existing = {
            "generatedAt": "2026-12-03T12:00:07+08:00",
            "rows": rows,
        }
        payload = dd.run_refresh(
            "tok",
            existing,
            now=datetime(2026, 12, 3, 15, 0, tzinfo=MYT),
            seed_history=True,
            fetch_fn=boom,
        )
        self.assertEqual(payload["generatedAt"], "2026-12-03T12:00:07+08:00")
        self.assertEqual(payload["rows"], dd.flatten_rows(dd.parse_rows(existing)))


class RefreshIdempotencyTests(unittest.TestCase):
    def test_rerun_does_not_double_count(self) -> None:
        now = datetime(2026, 12, 4, 0, 5, tzinfo=MYT)
        first = dd.run_refresh(
            "tok",
            {},
            now=now,
            fetch_fn=_fake_fetch_constant(5),
        )
        second = dd.run_refresh(
            "tok",
            first,
            now=now,
            fetch_fn=_fake_fetch_constant(5),
        )
        self.assertEqual(first["rows"], second["rows"])
        for a, b in zip(first["sites"], second["sites"]):
            self.assertEqual(a["total"], b["total"])
            self.assertEqual(a["openingBalance"]["value"], b["openingBalance"]["value"])

    def test_revised_value_inside_three_day_window_is_overwritten(self) -> None:
        # 30 Dec 06:00 MYT: yesterday is 29 Dec; window is 27–29 Dec.
        now = datetime(2026, 12, 30, 6, 0, tzinfo=MYT)
        existing = {
            "rows": [
                {
                    "site": "pcds2030.com",
                    "date": "2026-12-27",
                    "visits": 100,
                    "views": 100,
                },
                {
                    "site": "pcds2030.com",
                    "date": "2026-12-28",
                    "visits": 17,
                    "views": 17,
                },
                {
                    "site": "pcds2030.com",
                    "date": "2026-12-29",
                    "visits": 100,
                    "views": 100,
                },
                {
                    "site": "hafiy.my",
                    "date": "2026-12-28",
                    "visits": 2,
                    "views": 8,
                },
            ]
        }

        def fake_fetch(token, site, start, end, path=None):
            out = {}
            day = start
            while day < end:
                if site.id == "pcds2030.com" and day == date(2026, 12, 29):
                    out[day.isoformat()] = {"visits": 18, "views": 38}
                elif site.id == "pcds2030.com" and day == date(2026, 12, 27):
                    out[day.isoformat()] = {"visits": 20, "views": 21}
                else:
                    out[day.isoformat()] = {"visits": 4, "views": 6}
                day += timedelta(days=1)
            return out

        payload = dd.run_refresh("tok", existing, now=now, fetch_fn=fake_fetch)
        by_site = dd.parse_rows(payload)
        self.assertEqual(
            by_site["pcds2030.com"]["2026-12-29"], {"visits": 18, "views": 38}
        )
        self.assertEqual(
            by_site["pcds2030.com"]["2026-12-27"], {"visits": 20, "views": 21}
        )
        self.assertEqual(
            by_site["pcds2030.com"]["2026-12-28"], {"visits": 4, "views": 6}
        )
        # Every site, including per-row views, is rewritten inside the window.
        self.assertEqual(
            by_site["hafiy.my"]["2026-12-28"], {"visits": 4, "views": 6}
        )
        for site in dd.SITES:
            with self.subTest(site=site.id):
                for day_key in ("2026-12-27", "2026-12-28", "2026-12-29"):
                    self.assertIn(day_key, by_site[site.id])
                    self.assertIn("visits", by_site[site.id][day_key])
                    self.assertIn("views", by_site[site.id][day_key])

    def test_day_outside_three_day_window_is_not_overwritten(self) -> None:
        now = datetime(2026, 12, 30, 6, 0, tzinfo=MYT)
        existing = {
            "rows": [
                {
                    "site": "hafiy.my",
                    "date": "2026-12-26",
                    "visits": 11,
                    "views": 13,
                },
                {
                    "site": "hafiy.my",
                    "date": "2026-12-27",
                    "visits": 5,
                    "views": 7,
                },
            ]
        }

        def fake_fetch(token, site, start, end, path=None):
            out = {}
            day = start
            while day < end:
                out[day.isoformat()] = {"visits": 99, "views": 101}
                day += timedelta(days=1)
            return out

        payload = dd.run_refresh("tok", existing, now=now, fetch_fn=fake_fetch)
        by_site = dd.parse_rows(payload)
        # 26 Dec is older than the 27–29 Dec window and stays frozen.
        self.assertEqual(
            by_site["hafiy.my"]["2026-12-26"], {"visits": 11, "views": 13}
        )
        self.assertEqual(
            by_site["hafiy.my"]["2026-12-27"], {"visits": 99, "views": 101}
        )

    def test_three_day_refresh_is_idempotent(self) -> None:
        now = datetime(2026, 12, 30, 6, 0, tzinfo=MYT)
        existing = {
            "rows": [
                {
                    "site": site.id,
                    "date": day,
                    "visits": 100,
                    "views": 100,
                }
                for site in dd.SITES
                for day in (
                    "2026-12-26",
                    "2026-12-27",
                    "2026-12-28",
                    "2026-12-29",
                )
            ]
        }

        def fake_fetch(token, site, start, end, path=None):
            out = {}
            day = start
            while day < end:
                out[day.isoformat()] = {"visits": 18, "views": 38}
                day += timedelta(days=1)
            return out

        first = dd.run_refresh("tok", existing, now=now, fetch_fn=fake_fetch)
        second = dd.run_refresh("tok", first, now=now, fetch_fn=fake_fetch)
        self.assertEqual(first["rows"], second["rows"])
        self.assertEqual(first["generatedAt"], second["generatedAt"])
        for a, b in zip(first["sites"], second["sites"]):
            self.assertEqual(a["total"], b["total"])
            self.assertEqual(a["views"]["total"], b["views"]["total"])
            self.assertEqual(a["yesterday"], b["yesterday"])
            self.assertEqual(a["views"]["yesterday"], b["views"]["yesterday"])
        by_site = dd.parse_rows(second)
        for site in dd.SITES:
            with self.subTest(site=site.id):
                self.assertEqual(
                    by_site[site.id]["2026-12-26"], {"visits": 100, "views": 100}
                )
                self.assertEqual(
                    by_site[site.id]["2026-12-29"], {"visits": 18, "views": 38}
                )

    def test_failed_fetch_does_not_wipe_existing_file(self) -> None:
        existing = dd.empty_payload(now=datetime(2026, 12, 3, 12, 0, tzinfo=MYT))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            dd.write_json(path, existing)
            before = path.read_text(encoding="utf-8")

            def boom(token, site, start, end, path=None):
                raise dd.GraphQLError("network error calling Cloudflare GraphQL: down")

            with self.assertRaises(dd.GraphQLError):
                dd.run_refresh(
                    "tok",
                    existing,
                    now=datetime(2026, 12, 4, 0, 5, tzinfo=MYT),
                    fetch_fn=boom,
                )
            after = path.read_text(encoding="utf-8")
            self.assertEqual(before, after)


class SchemaTests(unittest.TestCase):
    def test_empty_payload_stable_shape(self) -> None:
        payload = dd.empty_payload(
            now=datetime(2026, 12, 3, 12, 0, tzinfo=MYT)
        )
        self.assertEqual(payload["schemaVersion"], 2)
        self.assertEqual(payload["dailyStart"], "2026-12-03")
        self.assertEqual(payload["openingBalanceThrough"], "2026-12-02")
        self.assertEqual(payload["rows"], [])
        totals = {s["site"]: s["total"] for s in payload["sites"]}
        self.assertEqual(totals["hafiy.my"], 193)
        self.assertEqual(totals["pcds2030.com"], 3226)
        self.assertEqual(totals["sde2030.com"], 420)
        view_totals = {s["site"]: s["views"]["total"] for s in payload["sites"]}
        self.assertEqual(view_totals["hafiy.my"], 210)
        self.assertEqual(view_totals["pcds2030.com"], 4580)
        self.assertEqual(view_totals["sde2030.com"], 470)
        self.assertEqual(view_totals["ai.sarawak.news"], 820)
        ai = next(s for s in payload["sites"] if s["site"] == "ai.sarawak.news")
        self.assertEqual(ai["views"]["openingBalance"]["start"], "2026-09-26")
        for site in payload["sites"]:
            self.assertNotIn("note", site)
            self.assertNotIn("note", site["openingBalance"])
            self.assertIn("views", site)
            self.assertEqual(
                site["views"]["openingBalance"]["through"], "2026-12-02"
            )


class SeedViewsOpeningTests(unittest.TestCase):
    def test_seed_views_does_not_change_visits(self) -> None:
        existing = {
            "generatedAt": "2026-12-10T06:00:47+08:00",
            "rows": [
                {"site": "hafiy.my", "date": "2026-12-03", "visits": 4},
                {"site": "hafiy.my", "date": "2026-12-09", "visits": 2},
            ],
        }

        def fake_fetch(token, site, start, end, path=None):
            out = {}
            day = start
            while day < end:
                out[day.isoformat()] = {"visits": 999, "views": 42}
                day += timedelta(days=1)
            return out

        # Patch opening fetch so seed-views-opening does not hit the network.
        original = dd.fetch_opening_views

        def fake_opening(token, site, *, max_days=dd.OPENING_VIEWS_CHUNK_MAX_DAYS):
            return {
                "site": site.id,
                "firstCloudflareDay": site.views_opening.start.isoformat(),
                "through": site.views_opening.through.isoformat(),
                "chunkMaxDays": max_days,
                "chunks": [],
                "openingViews": site.views_opening.value,
            }

        dd.fetch_opening_views = fake_opening  # type: ignore[assignment]
        try:
            payload = dd.run_refresh(
                "tok",
                existing,
                now=datetime(2026, 12, 10, 12, 0, tzinfo=MYT),
                seed_views_opening=True,
                fetch_fn=fake_fetch,
            )
        finally:
            dd.fetch_opening_views = original  # type: ignore[assignment]

        by_site = dd.parse_rows(payload)
        self.assertEqual(by_site["hafiy.my"]["2026-12-03"]["visits"], 4)
        self.assertEqual(by_site["hafiy.my"]["2026-12-03"]["views"], 42)
        self.assertEqual(by_site["hafiy.my"]["2026-12-09"]["visits"], 2)
        self.assertEqual(by_site["hafiy.my"]["2026-12-09"]["views"], 42)


class DisplayPathTests(unittest.TestCase):
    def test_display_path_relative_inside_root(self) -> None:
        inside = dd.ROOT / "dashboard" / "data.json"
        self.assertEqual(dd.display_path(inside), "dashboard/data.json")

    def test_display_path_absolute_outside_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "out.json"
            shown = dd.display_path(outside)
            self.assertTrue(Path(shown).is_absolute())
            self.assertEqual(Path(shown), outside.resolve())

    def test_main_out_outside_repo_does_not_crash_after_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "data.json"
            code = dd.main(["--init", "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertTrue(out.is_file())


class DashboardWorkflowEnvTests(unittest.TestCase):
    def test_commit_step_reads_mode_from_env_not_shell_interpolation(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "dashboard-data.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("DASHBOARD_MODE:", workflow)
        self.assertNotIn("${{ github.event.inputs.mode }}", workflow.split("run:", 1)[-1])
        # Commit step must compare the env var, not a GitHub expression in bash.
        commit_idx = workflow.index("Commit data.json if changed")
        commit_block = workflow[commit_idx:]
        self.assertIn("DASHBOARD_MODE:", commit_block)
        self.assertIn('"$DASHBOARD_MODE"', commit_block)
        self.assertNotIn("${{ github.event.inputs.mode }}", commit_block)
        self.assertNotIn("pull_request:", workflow)


if __name__ == "__main__":
    unittest.main()
