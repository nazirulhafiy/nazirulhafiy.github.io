#!/usr/bin/env python3
"""Unit tests for dashboard Cloudflare query building and running totals."""

from __future__ import annotations

import copy
import re
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dashboard_data as dd  # noqa: E402

MYT = ZoneInfo("Asia/Kuching")


class DashboardQueryBuilderTests(unittest.TestCase):
    def test_myt_day_bounds_are_utc_1600z(self) -> None:
        geq, lt = dd.myt_day_bounds(date(2026, 12, 2))
        self.assertEqual(geq, "2026-12-01T16:00:00Z")
        self.assertEqual(lt, "2026-12-02T16:00:00Z")

    def test_daily_batch_query_emits_one_filter_per_myt_day(self) -> None:
        site = dd.SiteConfig(
            id="hafiy.my",
            name="hafiy.my",
            site_tag="074be6411e7648d5bccddf3a976c72b6",
            hosts=("hafiy.my", "www.hafiy.my"),
        )
        days = [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
        query = dd.build_daily_batch_query(dd.ACCOUNT_TAG, site, days)

        for day in days:
            alias = dd.day_alias(day)
            self.assertIn(f"{alias}: rumPageloadEventsAdaptiveGroups(", query)
            geq, lt = dd.myt_day_bounds(day)
            self.assertIn(f'datetime_geq: "{geq}"', query)
            self.assertIn(f'datetime_lt: "{lt}"', query)
            self.assertTrue(geq.endswith("T16:00:00Z"), geq)
            self.assertTrue(lt.endswith("T16:00:00Z"), lt)

        self.assertEqual(query.count("rumPageloadEventsAdaptiveGroups("), 3)
        self.assertEqual(len(re.findall(r"\bbot: 0\b", query)), 3)
        self.assertEqual(
            len(re.findall(r'userAgentOS_neq: "Linux"', query)), 3
        )
        self.assertIn('siteTag: "074be6411e7648d5bccddf3a976c72b6"', query)
        self.assertIn('requestHost_in: ["hafiy.my", "www.hafiy.my"]', query)
        self.assertIn("limit: 1", query)
        self.assertNotIn("datetimeHour", query)
        self.assertNotIn("orderBy", query)


class RunningTotalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.site = dd.SITES[0]
        self.today = date(2026, 12, 3)
        self.yesterday = date(2026, 12, 2)

    def _history(self, mapping: dict[str, int]) -> dict[str, int]:
        return dict(sorted(mapping.items()))

    def test_total_sums_from_total_start_not_rolling_window(self) -> None:
        history = {
            "2026-09-03": 999,  # before TOTAL_START — must be ignored
            "2026-09-04": 10,
            "2026-09-05": 5,
            "2026-12-01": 3,
            "2026-12-02": 2,
        }
        series = dd.metrics_from_history(history, self.today)
        self.assertEqual(series.total_since, "2026-09-04")
        self.assertEqual(series.total, 10 + 5 + 3 + 2)
        self.assertNotIn("2026-09-03", series.history)
        self.assertEqual(series.yesterday, 2)

    def test_plan_fetch_includes_overlap_and_gaps(self) -> None:
        prior = {
            "2026-09-04": 1,
            "2026-11-20": 2,
            # gap: 2026-11-21 missing
            "2026-11-22": 3,
        }
        retention = date(2026, 11, 1)
        planned = dd.plan_fetch_days(prior, self.today, retention)
        planned_keys = {d.isoformat() for d in planned}
        # Recent overlap includes yesterday back OVERLAP_DAYS.
        self.assertIn("2026-12-02", planned_keys)
        self.assertIn("2026-11-23", planned_keys)  # inside overlap, missing
        # Gap inside retention
        self.assertIn("2026-11-21", planned_keys)
        # Already present and outside overlap should not be required solely for presence
        # (11-20 is outside 10-day overlap ending 12-02: overlap starts 11-23)
        self.assertNotIn("2026-11-20", planned_keys)

    def test_rerun_does_not_double_count(self) -> None:
        calls: list[tuple[date, date]] = []

        def fake_fetch(token, site, start, end, path=None):
            calls.append((start, end))
            out = {}
            day = start
            while day < end:
                out[day.isoformat()] = 7
                day += timedelta(days=1)
            return out

        prior = {
            d.isoformat(): 7
            for d in dd.iter_myt_days(dd.TOTAL_START, self.today)
        }
        first = dd.build_series(
            "tok",
            self.site,
            self.today,
            prior,
            fetch_fn=fake_fetch,
            retention_earliest=dd.TOTAL_START,
        )
        second = dd.build_series(
            "tok",
            self.site,
            self.today,
            first.history,
            fetch_fn=fake_fetch,
            retention_earliest=dd.TOTAL_START,
        )
        self.assertEqual(first.total, second.total)
        self.assertEqual(first.yesterday, second.yesterday)
        self.assertEqual(first.last_7_days, second.last_7_days)
        self.assertEqual(first.history, second.history)
        # Overlap re-fetch upserts same values — no inflation.
        self.assertEqual(second.total, sum(second.history.values()))

    def test_gap_backfill_fills_missing_days(self) -> None:
        def fake_fetch(token, site, start, end, path=None):
            out = {}
            day = start
            while day < end:
                out[day.isoformat()] = 4
                day += timedelta(days=1)
            return out

        # History missing a mid-window day still inside retention.
        prior = {
            d.isoformat(): 1
            for d in dd.iter_myt_days(date(2026, 11, 1), self.today)
            if d != date(2026, 11, 15)
        }
        series = dd.build_series(
            "tok",
            self.site,
            self.today,
            prior,
            fetch_fn=fake_fetch,
            retention_earliest=date(2026, 11, 1),
        )
        self.assertEqual(series.history.get("2026-11-15"), 4)

    def test_days_older_than_retention_are_kept(self) -> None:
        def fake_fetch(token, site, start, end, path=None):
            out = {}
            day = start
            while day < end:
                out[day.isoformat()] = 2
                day += timedelta(days=1)
            return out

        prior = {"2026-09-04": 100, "2026-09-05": 50}
        # Retention only covers last ~30 days; old stored days must remain.
        series = dd.build_series(
            "tok",
            self.site,
            self.today,
            prior,
            fetch_fn=fake_fetch,
            retention_earliest=date(2026, 11, 3),
        )
        self.assertEqual(series.history["2026-09-04"], 100)
        self.assertEqual(series.history["2026-09-05"], 50)
        self.assertGreaterEqual(series.total, 150)

    def test_failed_fetch_does_not_wipe_existing_file(self) -> None:
        existing = {
            "status": "ok",
            "sites": [
                {
                    "id": "hafiy.my",
                    "history": {"2026-09-04": 42},
                    "total": 42,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            dd.write_json(path, existing)
            before = path.read_text(encoding="utf-8")

            def boom(token, site, start, end, path=None):
                raise dd.GraphQLError("network error calling Cloudflare GraphQL: down")

            with self.assertRaises(dd.GraphQLError):
                dd.build_payload(
                    "tok",
                    existing,
                    now=datetime(2026, 12, 3, 12, 0, tzinfo=MYT),
                    fetch_fn=boom,
                    retention_earliest=dd.TOTAL_START,
                )
            # Simulate main(): on error, do not write.
            after = path.read_text(encoding="utf-8")
            self.assertEqual(before, after)

    def test_detect_retention_earliest_binary_search(self) -> None:
        earliest_ok = date(2026, 10, 1)

        def fake_fetch(token, site, start, end, path=None):
            if start < earliest_ok:
                raise dd.GraphQLError("time range exceeds retention")
            return {start.isoformat(): 1}

        found = dd.detect_retention_earliest(
            "tok",
            self.site,
            self.today,
            fetch_fn=fake_fetch,
        )
        self.assertEqual(found, earliest_ok)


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
            code = dd.main(["--placeholder", "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertTrue(out.is_file())


class FullRefreshTests(unittest.TestCase):
    def test_plan_fetch_full_refresh_covers_all_retained_days(self) -> None:
        today = date(2026, 12, 3)
        retention = date(2026, 11, 1)
        prior = {
            "2026-09-04": 1,  # older than retention — kept in history, not re-fetched
            "2026-11-15": 2,
        }
        planned = dd.plan_fetch_days(
            prior, today, retention, full_refresh=True
        )
        self.assertEqual(planned[0], retention)
        self.assertEqual(planned[-1], date(2026, 12, 2))
        self.assertEqual(len(planned), (date(2026, 12, 2) - retention).days + 1)
        # Nightly overlap mode must not pull the whole retained window.
        nightly = dd.plan_fetch_days(prior, today, retention, full_refresh=False)
        self.assertLess(len(nightly), len(planned))

    def test_full_refresh_upserts_but_keeps_pre_retention_history(self) -> None:
        today = date(2026, 12, 3)
        site = dd.SITES[0]
        fetched: list[tuple[date, date]] = []

        def fake_fetch(token, site_cfg, start, end, path=None):
            fetched.append((start, end))
            out = {}
            day = start
            while day < end:
                out[day.isoformat()] = 9
                day += timedelta(days=1)
            return out

        prior = {"2026-09-04": 100, "2026-11-10": 1}
        series = dd.build_series(
            "tok",
            site,
            today,
            prior,
            fetch_fn=fake_fetch,
            retention_earliest=date(2026, 11, 1),
            full_refresh=True,
        )
        self.assertEqual(series.history["2026-09-04"], 100)
        self.assertEqual(series.history["2026-11-10"], 9)
        self.assertTrue(fetched)
        # Full refresh should request from retention earliest, not just overlap.
        self.assertEqual(fetched[0][0], date(2026, 11, 1))


class MigrateSeedTests(unittest.TestCase):
    def test_migrate_recomputes_total_from_history(self) -> None:
        raw = {
            "generated_at": "2026-12-03T10:41:51+08:00",
            "status": "ok",
            "sites": [
                {
                    "id": "hafiy.my",
                    "name": "hafiy.my",
                    "url": "https://hafiy.my/",
                    "total": 0,
                    "history": {
                        "2026-09-03": 9,
                        "2026-09-04": 10,
                        "2026-12-02": 2,
                    },
                }
            ],
        }
        out = dd.migrate_running_total_payload(
            copy.deepcopy(raw), today_myt=date(2026, 12, 3)
        )
        self.assertEqual(out["total_start"], "2026-09-04")
        site = out["sites"][0]
        self.assertEqual(site["total_since"], "2026-09-04")
        self.assertEqual(site["total"], 12)
        self.assertNotIn("2026-09-03", site["history"])
        self.assertIn(dd.TOTAL_START.isoformat(), dd.DATA_NOTE)


if __name__ == "__main__":
    unittest.main()
