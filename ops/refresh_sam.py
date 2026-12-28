"""Refresh SAM.gov opportunities using the isolated backend worker and local DB socket."""
import argparse
import fcntl
import json
import subprocess
import sys
from datetime import datetime

from refresh_market import COMPOSE, PACIFIC, PSQL, ROOT, run


def publish(batch: dict, psql: list[str]) -> None:
    if not (1 <= batch["pages"] <= 10 and isinstance(batch["partial"], bool)
            and isinstance(batch["notices"], list) and len(batch["notices"]) <= batch["pages"] * 1000):
        raise ValueError("Invalid SAM.gov batch")
    # COPY a single JSON object. No upstream field is interpolated into SQL.
    data = json.dumps(batch, allow_nan=False).encode("ascii") + b"\n\\.\n"
    sql = (ROOT / "ops/publish_sam.psql").read_bytes().replace(b"-- COPY DATA HERE", data)
    print("SAM.gov status | requests | notices", run(psql, sql).decode().strip())


def refresh(psql: list[str]) -> None:
    last = run(psql, b"""
        BEGIN READ ONLY;
        SET LOCAL ROLE govtracts_reader;
        SELECT max(finished_at) FROM ingestion_runs
        WHERE source='sam.gov' AND status IN ('succeeded', 'partial');
        COMMIT;
    """).decode().strip()
    if last and datetime.fromisoformat(last).astimezone(PACIFIC).date() >= datetime.now(PACIFIC).date():
        print("SAM.gov already refreshed today")
        return
    cmd = COMPOSE + ["-f", "compose.sam.yaml", "run", "--rm", "--no-deps", "-T", "sam-refresh"]
    publish(json.loads(run(cmd)), psql)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    with (ROOT / "private/sam-refresh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            refresh(PSQL)
        except subprocess.CalledProcessError:
            sys.exit("SAM.gov refresh failed. Previous data retained.")
