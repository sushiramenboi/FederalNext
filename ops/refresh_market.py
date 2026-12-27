"""Run the public search in isolation and publish its data through the existing local DB socket."""
from __future__ import annotations

import argparse
import fcntl
import json
import subprocess
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ["docker", "compose"]
PSQL = COMPOSE + ["exec", "-T", "db", "psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "govtracts_demo"]
PACIFIC = ZoneInfo("America/Los_Angeles")


def run(args: list[str], data: bytes = b"") -> bytes:
    return subprocess.run(args, cwd=ROOT, check=True, input=data, stdout=subprocess.PIPE).stdout


def latest() -> datetime | None:
    stamp = run(PSQL, b"""
        BEGIN READ ONLY;
        SET LOCAL ROLE govtracts_reader;
        SELECT max(finished_at) FROM ingestion_runs
        WHERE source='usaspending' AND job_type='cyber-it-v1' AND status='succeeded';
        COMMIT;
    """).decode().strip()
    return datetime.fromisoformat(stamp) if stamp else None


def payload(batch: dict) -> bytes:
    # All upstream text goes through COPY as a single escaped JSON value per line.
    # The downloader cannot supply SQL, psql commands, or the transaction outcome.
    rows = batch["awards"]
    if not rows or not 0 < batch["pages"] or len(rows) > batch["records"]:
        raise ValueError("Empty or invalid download")
    if sum(Decimal(str(row["Award Amount"])) for row in rows) != Decimal(batch["amount"]):
        raise ValueError("Unexpected download total")
    summary = dict(started=batch["started"], pages=batch["pages"], records=batch["records"],
                   amount=batch["amount"], awards=len(rows))
    lines = [json.dumps(summary), r"\.", "COPY incoming (item) FROM STDIN WITH (FORMAT csv, QUOTE E'\\x01', DELIMITER E'\\t');"]
    for row in rows:
        url = "https://api.usaspending.gov/api/v2/awards/" + quote(row["generated_internal_id"], safe="") + "/"
        lines.append(json.dumps({"raw": row, "url": url, "normalized": " ".join(row["Recipient Name"].split()).casefold()}))
    return ("\n".join(lines) + "\n\\.\n").encode("ascii")


def publish(batch: dict, dry_run: bool) -> None:
    template = (ROOT / "ops/publish_market.psql").read_bytes()
    before, after = template.split(b"-- COPY DATA HERE")
    transaction = before + payload(batch) + after
    result = run(PSQL, transaction + (b"ROLLBACK;\n" if dry_run else b"COMMIT;\n"))
    print("Rolled back test" if dry_run else "Published", result.decode().strip())


def refresh(dry_run_days: int | None) -> None:
    last = latest()
    cmd = COMPOSE + ["-f", "compose.refresh.yaml", "run", "--rm", "--no-deps", "-T", "refresh"]
    if dry_run_days:
        cmd += ["--dry-run-days", str(dry_run_days)]
    elif last:
        if last.astimezone(PACIFIC).date() >= datetime.now(PACIFIC).date():
            print("Already refreshed today", last.astimezone(PACIFIC))
            return
        cmd += ["--last-success", last.isoformat()]
    batch = json.loads(run(cmd))
    if latest() != last:
        raise RuntimeError("Dataset changed while downloading. Skipping import.")
    publish(batch, dry_run_days is not None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run-days", type=int, help="Test a short date range and roll back all writes")
    args = parser.parse_args()
    if args.dry_run_days is not None and args.dry_run_days < 1:
        parser.error("--dry-run-days must be positive")
    with (ROOT / "private/refresh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        refresh(args.dry_run_days)
