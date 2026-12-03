#!/usr/bin/env python3
"""Unit tests for dashboard Cloudflare query building (no network)."""

from __future__ import annotations

import re
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dashboard_data as dd  # noqa: E402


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
            # MYT midnight is always 16:00Z the previous UTC calendar day.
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
        # Wide multi-day windows / hourly series must not sneak back in.
        self.assertNotIn("datetimeHour", query)
        self.assertNotIn("orderBy", query)


if __name__ == "__main__":
    unittest.main()
