"""Run against a disposable schema with GOVTRACTS_TEST_DB_CONTAINER set to its name."""
import os
import subprocess
import unittest
from decimal import Decimal

from ops.refresh_market import ROOT, payload


def record(key, modified="2026-12-20", amount=100):
    return {
        "generated_internal_id": key, "Award ID": key, "Last Modified Date": modified,
        "Recipient UEI": "EXAMPLE12345", "Recipient Name": "Example",
        "Awarding Agency Code": "001", "Awarding Agency": "Example agency",
        "Award Amount": amount, "Base Obligation Date": "2026-09-01",
    }


@unittest.skipUnless(os.getenv("GOVTRACTS_TEST_DB_CONTAINER"), "Requires an isolated test database")
class PublishTests(unittest.TestCase):
    def trial(self, rows, corrupt=None):
        # Shadow all four target tables for this transaction and always roll it back.
        setup = b"""
        CREATE TEMP TABLE awards (LIKE public.awards INCLUDING ALL);
        CREATE TEMP TABLE agencies (LIKE public.agencies INCLUDING ALL);
        CREATE TEMP TABLE vendors (LIKE public.vendors INCLUDING ALL);
        CREATE TEMP TABLE ingestion_runs (LIKE public.ingestion_runs INCLUDING ALL);
        INSERT INTO awards (id, usa_generated_id, award_id, source_updated_at, obligation_amount,
                            raw_payload, fetched_at, created_at, updated_at)
        VALUES (gen_random_uuid(), 'A', 'A', '2026-12-20', 75, '{}', now(), now(), now());
        """
        batch = dict(started="2026-12-22T05:00:00-08:00", pages=1, records=len(rows), awards=rows,
                     amount=str(sum(Decimal(str(r["Award Amount"])) for r in rows)))
        data = payload(batch)
        if corrupt:
            data = corrupt(data)
        sql = (ROOT / "ops/publish_market.psql").read_bytes().replace(
            b"CREATE TEMP TABLE summary", setup + b"CREATE TEMP TABLE summary"
        ).replace(b"-- COPY DATA HERE", data)
        sql += b"""
        SELECT usa_generated_id, obligation_amount FROM awards ORDER BY 1;
        SELECT canonical_name FROM vendors ORDER BY 1;
        SELECT name FROM agencies ORDER BY 1;
        ROLLBACK;
        """
        return subprocess.run(
            ["docker", "exec", "-i", os.environ["GOVTRACTS_TEST_DB_CONTAINER"],
             "psql", "-XqAt", "-U", "govtracts_owner", "-d", "govtracts_demo", "-v", "ON_ERROR_STOP=1"],
            input=sql, capture_output=True, check=False,
        )

    def test_older_version_cannot_overwrite_award_or_related_names(self):
        older = record("A", "2026-12-19", 1000)
        older.update({"Recipient Name": "Old name", "Awarding Agency": "Old agency"})
        result = self.trial([older, record("B", "2026-12-18")])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"A|75.00\nB|100.00\nExample\nExample agency", result.stdout)

    def test_newer_and_same_time_corrections_still_apply(self):
        for day in ("2026-12-20", "2026-12-21"):
            with self.subTest(day=day):
                result = self.trial([record("A", day, 120.55)])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(b"A|120.55", result.stdout)

    def test_entirely_older_batch_cannot_advance_freshness(self):
        result = self.trial([record("A", "2026-12-19")])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"older", result.stderr)

    def test_corrupt_counts_and_amounts_still_fail(self):
        for before, after, error in [
            (b'"awards": 1', b'"awards": 2', b"award count mismatch"),
            (b'"amount": "100"', b'"amount": "123"', b"amount mismatch"),
        ]:
            with self.subTest(field=before):
                result = self.trial([record("B")], lambda data: data.replace(before, after, 1))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)

    def test_storage_rounding_still_fails_when_other_award_is_older(self):
        result = self.trial([record("A", "2026-12-19"), record("B", amount=100.001)])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"failed reconciliation", result.stderr)
