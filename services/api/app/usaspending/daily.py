"""Daily refresh of the Cyber/IT dataset. Only publish a complete, reconciled import."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
import json
import sys
from zoneinfo import ZoneInfo

from app.core.config import UsaSpendingSettings
from app.usaspending.client import UsaSpendingClient, UsaSpendingError
from app.usaspending.ingestion import UsaSpendingIngestion, parse_date, parse_datetime, parse_decimal, utc_now
from app.usaspending.preset import CYBER_IT_V1

PACIFIC = ZoneInfo("America/Los_Angeles")
FIRST_DAY = date(2026, 9, 1)
# Revisit delayed postings and revisions, even after missing a scheduled run.
OVERLAP = timedelta(days=120)
Record = dict[str, Any]


def window_start(last_success: datetime | None) -> date:
    if not last_success:
        return FIRST_DAY
    return max(FIRST_DAY, last_success.astimezone(PACIFIC).date() - OVERLAP)


@dataclass
class Batch:
    awards: dict[str, Record] = field(default_factory=dict)
    pages: int = 0
    records: int = 0

    def add(self, row: Record) -> None:
        if not isinstance(row, dict) or not all(
            isinstance(row.get(k), str) and row[k].strip()
            for k in ("generated_internal_id", "Award ID", "Recipient Name", "Awarding Agency", "Awarding Agency Code")
        ):
            raise UsaSpendingError("missing_award_identity")
        if not isinstance(row.get("Recipient UEI"), str) or not row["Recipient UEI"].strip():
            raise UsaSpendingError("missing_vendor_identity")
        amount = parse_decimal(row.get("Award Amount"))
        if (amount is None or not amount.is_finite() or not parse_date(row.get("Base Obligation Date"))
                or not parse_datetime(row.get("Last Modified Date"))):
            raise UsaSpendingError("invalid_award_fields")
        key = row["generated_internal_id"]
        previous = self.awards.get(key)
        if previous and previous != row:
            raise UsaSpendingError("inconsistent_award")
        self.awards[key] = row
        self.records += 1

    def merge(self, other: Batch) -> None:
        for row in other.awards.values():
            self.add(row)
        self.records += other.records - len(other.awards)
        self.pages += other.pages


def fetch_rule(client: UsaSpendingClient, rule: Record, start: date, end: date) -> Batch:
    filters = {**rule, "time_period": [{"start_date": start.isoformat(), "end_date": end.isoformat()}]}
    expected = client.count_contracts(filters)
    batch = Batch()
    if expected >= 10_000:
        if start == end:
            raise UsaSpendingError("single_day_exceeds_search_limit")
        middle = start + (end - start) // 2
        batch.merge(fetch_rule(client, rule, start, middle))
        batch.merge(fetch_rule(client, rule, middle + timedelta(days=1), end))
    else:
        for body, data in client.iter_award_pages(filters, 100, max_pages=100):
            meta, rows = data.get("page_metadata"), data.get("results")
            if (not isinstance(rows, list) or not isinstance(meta, dict)
                    or meta.get("page") != body["page"] or not isinstance(meta.get("hasNext"), bool)):
                raise UsaSpendingError("invalid_page")
            batch.pages += 1
            for row in rows:
                batch.add(row)
            if not meta["hasNext"]:
                break
        else:
            raise UsaSpendingError("incomplete_pagination")
    if len(batch.awards) != expected:
        raise UsaSpendingError("award_count_mismatch")
    return batch


def download(client: UsaSpendingClient, start: date, end: date) -> Batch:
    filters = UsaSpendingIngestion.rule_filters(CYBER_IT_V1, start, end)
    batch = Batch()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(lambda rule: fetch_rule(client, rule, start, end), filters):
            batch.merge(result)
    if not batch.awards:
        raise UsaSpendingError("empty_import")
    return batch


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--last-success", type=datetime.fromisoformat)
    parser.add_argument("--dry-run-days", type=int)
    args = parser.parse_args()
    started = utc_now()
    today = started.astimezone(PACIFIC).date()
    start = today - timedelta(days=args.dry_run_days - 1) if args.dry_run_days else window_start(args.last_success)
    print(f"Fetching {CYBER_IT_V1.identifier} for {start} through {today}", file=sys.stderr)
    batch = download(UsaSpendingClient(UsaSpendingSettings()), start, today)
    print(f"Checked {batch.pages} pages, {len(batch.awards)} distinct awards", file=sys.stderr)
    json.dump({
        "started": started.isoformat(), "pages": batch.pages, "records": batch.records,
        "awards": list(batch.awards.values()),
        "amount": str(sum(parse_decimal(row["Award Amount"]) for row in batch.awards.values())),
    }, sys.stdout)


if __name__ == "__main__":
    main()
