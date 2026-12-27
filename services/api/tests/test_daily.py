from datetime import date, datetime, timezone
from unittest import TestCase
from unittest.mock import Mock

from app.usaspending.client import UsaSpendingError
from app.usaspending.daily import Batch, fetch_rule, window_start


def award(key: str) -> dict:
    return {
        "generated_internal_id": key, "Award ID": key, "Recipient Name": "Example",
        "Recipient UEI": "EXAMPLE12345", "Awarding Agency": "Agency", "Awarding Agency Code": "001",
        "Award Amount": 100.01, "Base Obligation Date": "2026-12-18", "Last Modified Date": "2026-12-19 15:20:00",
        "NAICS": {"code": "541512"}, "PSC": {"code": "D301"},
    }


def page(*ids: str) -> list:
    return [({"page": 1}, {"page_metadata": {"page": 1, "hasNext": False}, "results": [award(k) for k in ids]})]


class DailyTests(TestCase):
    start = date(2026, 12, 20)
    end = date(2026, 12, 21)

    def test_window_uses_pacific_day_of_last_success(self):
        self.assertEqual(window_start(None), date(2026, 9, 1))
        self.assertEqual(window_start(datetime(2027, 3, 3, 1, tzinfo=timezone.utc)), date(2026, 11, 2))

    def test_short_and_repeated_pages_fail(self):
        for rows in (page("a"), page("a", "a")):
            client = Mock()
            client.count_contracts.return_value = 2
            client.iter_award_pages.return_value = iter(rows)
            with self.assertRaisesRegex(UsaSpendingError, "count_mismatch"):
                fetch_rule(client, {}, self.start, self.end)

    def test_truncated_last_page_fails(self):
        client = Mock()
        client.count_contracts.return_value = 1
        response = page("a")
        response[0][1]["page_metadata"]["hasNext"] = True
        client.iter_award_pages.return_value = iter(response)
        with self.assertRaisesRegex(UsaSpendingError, "incomplete_pagination"):
            fetch_rule(client, {}, self.start, self.end)

    def test_dates_split_and_deduplicate(self):
        client = Mock()
        client.count_contracts.side_effect = [10_000, 5001, 5000]
        client.iter_award_pages.side_effect = [
            iter(page(*(str(i) for i in range(5001)))),
            iter(page(*(str(i) for i in range(5000, 10000)))),
        ]
        result = fetch_rule(client, {"naics_codes": ["541512"]}, self.start, self.end)
        self.assertEqual((len(result.awards), result.records), (10000, 10001))
        calls = client.count_contracts.call_args_list
        self.assertEqual(calls[1].args[0]["time_period"][0]["end_date"], "2026-12-20")
        self.assertEqual(calls[2].args[0]["time_period"][0]["start_date"], "2026-12-21")

    def test_conflicting_or_invalid_awards_fail(self):
        batch = Batch()
        batch.add(award("a"))
        with self.assertRaisesRegex(UsaSpendingError, "inconsistent_award"):
            batch.add({**award("a"), "Award Amount": 1.23})
        with self.assertRaisesRegex(UsaSpendingError, "invalid_award_fields"):
            batch.add({**award("b"), "Award Amount": None})
