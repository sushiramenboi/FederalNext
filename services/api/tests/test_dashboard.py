from datetime import date, datetime, timezone
from unittest import TestCase
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes.dashboard import GrowthIndex, _growing_businesses, _history, awardees, dashboard, growing_businesses


class DashboardTests(TestCase):
    def test_year_boundary_and_missing_months(self):
        conn = MagicMock()
        conn.execute.return_value.mappings.return_value = []
        empty = _history(conn, date(2027, 1, 10))
        self.assertEqual(len(empty["years"]), 12)
        self.assertEqual(empty["years"][0]["year"], 2016)
        self.assertEqual(len(empty["months"]), 49)
        self.assertEqual(empty["months"][-1], {"period": "2027-01", "amount": 0, "awards": 0})
        self.assertEqual(len(_history(conn, date(2026, 12, 18))["months"]), 60)

    def test_empty_search_response_and_parameter_binding(self):
        db = MagicMock()
        conn = db.engine.connect.return_value.__enter__.return_value
        conn.execute.return_value.mappings.return_value.all.return_value = []
        self.assertEqual(awardees(db, "  Example  A&B  "), {"count": 0, "rows": []})
        self.assertEqual(conn.execute.call_args.args[1], {"q": "example a&b"})
        self.assertIn("READ ONLY", conn.exec_driver_sql.call_args_list[0].args[0])

    def test_unavailable_database(self):
        db = MagicMock()
        db.engine.connect.side_effect = SQLAlchemyError("internal error")
        with self.assertRaises(HTTPException) as failure:
            dashboard(db)
        self.assertEqual(failure.exception.status_code, 503)
        self.assertEqual(failure.exception.detail, {"status": "not_ready"})


class GrowthCacheTests(TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.conn = self.db.engine.connect.return_value.__enter__.return_value
        self.request = MagicMock()
        self.request.app.state.growth_index = GrowthIndex()
        self.first = datetime(2026, 12, 21, 13, tzinfo=timezone.utc)
        self.second = datetime(2026, 12, 22, 13, tzinfo=timezone.utc)

    @patch("app.api.routes.dashboard._growing_businesses")
    def test_cache_including_empty_result_expires_on_successful_import(self, query):
        self.conn.scalar.side_effect = [self.first, self.first, self.second, self.second]
        query.side_effect = [[], [{"name": "Example"}]]
        for stamp, rows in [(self.first, []), (self.second, [{"name": "Example"}])]:
            for _ in range(2):
                data = growing_businesses(self.request, self.db)
                self.assertEqual(data, {"updated": stamp.isoformat(), "rows": rows})
        self.assertEqual(query.call_count, 2)
        self.assertIn("READ ONLY", self.conn.exec_driver_sql.call_args_list[0].args[0])

    @patch("app.api.routes.dashboard._growing_businesses")
    def test_failed_query_can_retry_and_missing_version_is_never_cached(self, query):
        self.conn.scalar.side_effect = [None, None, self.first, self.first, self.first]
        query.side_effect = [[], [], SQLAlchemyError("timeout"), [{"name": "Example"}]]
        growing_businesses(self.request, self.db)
        growing_businesses(self.request, self.db)
        with self.assertRaises(HTTPException) as failure:
            growing_businesses(self.request, self.db)
        self.assertEqual(failure.exception.status_code, 503)
        for _ in range(2):
            self.assertEqual(growing_businesses(self.request, self.db)["rows"], [{"name": "Example"}])
        self.assertEqual(query.call_count, 4)

    @patch("app.api.routes.dashboard._growing_businesses")
    def test_older_snapshot_cannot_replace_newer_cache(self, query):
        self.conn.scalar.side_effect = [self.second, self.first, self.second]
        query.side_effect = [[{"name": "New"}], [{"name": "Old"}]]
        for expected in ["New", "Old", "New"]:
            self.assertEqual(growing_businesses(self.request, self.db)["rows"][0]["name"], expected)
        self.assertEqual(query.call_count, 2)


class GrowingBusinessTests(TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        self.conn = engine.connect()
        self.addCleanup(self.conn.close)
        self.conn.exec_driver_sql("CREATE TABLE vendors (id INT, canonical_name TEXT, uei TEXT)")
        self.conn.exec_driver_sql("""
            CREATE TABLE awards (vendor_id INT, base_obligation_date DATE, obligation_amount NUMERIC,
                                 award_id TEXT, usa_generated_id TEXT)
        """)

    def add_company(self, vendor, amounts, days=None, identified=True):
        self.conn.exec_driver_sql("INSERT INTO vendors VALUES (?, 'Same name', ?)",
                                  (vendor, f"UEI{vendor}" if identified else None))
        for i, amount in enumerate(amounts):
            day = days[i] if days else i + 1
            self.conn.exec_driver_sql("INSERT INTO awards VALUES (?, ?, ?, ?, ?)", (
                vendor, f"2026-09-{day:02}" if day else None, amount, f"A{vendor}-{i}", f"ID{vendor}-{i}",
            ))

    def test_compares_each_company_by_date_and_orders_by_closest_start(self):
        self.add_company(1, [80_000, 110_000])
        self.add_company(2, [299_999.99, 50_000, 70_000], days=[24, 1, 9])
        self.add_company(3, [50_000, 60_000])
        rows = _growing_businesses(self.conn)
        self.assertEqual([row["uei"] for row in rows], ["UEI2", "UEI3", "UEI1"])
        self.assertEqual(rows[0], {
            "uei": "UEI2", "name": "Same name", "awards": 3, "total": 419_999.99,
            "first_date": "2026-09-01", "first_amount": 50_000, "first_award": "A2-1", "first_id": "ID2-1",
            "latest_date": "2026-09-24", "latest_amount": 299_999.99, "latest_award": "A2-0", "latest_id": "ID2-0",
        })

    def test_limits_apply_to_true_endpoints_and_growth_must_be_positive(self):
        self.add_company(1, [49_999.99, 60_000, 90_000])
        self.add_company(2, [50_000, 120_000, 300_000])
        self.add_company(3, [60_000, 60_000])
        self.add_company(4, [90_000, 60_000])
        self.add_company(5, [50_000])
        self.add_company(6, [200_000])
        self.assertEqual(_growing_businesses(self.conn), [])

    def test_skips_tied_dates_and_incomplete_records(self):
        self.add_company(1, [50_000, 110_000], days=[1, 1])
        self.add_company(2, [50_000, 60_000, 110_000], days=[1, 1, 2])
        self.add_company(3, [50_000, 60_000, 110_000], days=[1, 2, 2])
        self.add_company(4, [50_000, None, 110_000])
        self.add_company(5, [50_000, 60_000, 110_000], days=[1, None, 2])
        self.add_company(6, [50_000, 110_000], identified=False)
        self.assertEqual(_growing_businesses(self.conn), [])
