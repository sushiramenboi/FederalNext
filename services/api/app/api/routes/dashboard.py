"""Read-only data for the market dashboard and awardee picker."""
from contextlib import contextmanager
from datetime import date, datetime
from threading import Lock
from typing import Annotated, Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import get_database
from app.api.routes.market import _freshness
from app.db.session import Database

router = APIRouter(prefix="/v1", tags=["market"])
Db = Annotated[Database, Depends(get_database)]


@contextmanager
def _snapshot(database: Database) -> Iterator[Connection]:
    # Keep every panel consistent even when the daily import commits mid-request.
    try:
        with database.engine.connect() as conn:
            conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            conn.exec_driver_sql("SET LOCAL statement_timeout = '3500ms'")
            yield conn
    except (OSError, SQLAlchemyError):
        raise HTTPException(status_code=503, detail={"status": "not_ready"}) from None


def _history(conn: Connection, end: date) -> dict:
    first = end.year - 11
    yearly = conn.execute(text("""
        SELECT extract(year FROM base_obligation_date)::int AS year,
               coalesce(sum(obligation_amount), 0) AS amount, count(*) AS awards,
               count(DISTINCT vendor_id) AS vendors, count(DISTINCT awarding_agency_id) AS agencies
        FROM awards WHERE base_obligation_date >= :first GROUP BY 1
    """), {"first": date(first, 1, 1)})
    years = {r.year: dict(r) for r in yearly.mappings()}
    monthly = conn.execute(text("""
        SELECT to_char(date_trunc('month', base_obligation_date), 'YYYY-MM') AS period,
               coalesce(sum(obligation_amount), 0) AS amount, count(*) AS awards
        FROM awards WHERE base_obligation_date >= :first GROUP BY 1
    """), {"first": date(end.year - 4, 1, 1)})
    months = {r.period: dict(r) for r in monthly.mappings()}
    # Fill gaps between reporting periods, never future months in a partial year.
    periods = [f"{year}-{month:02d}" for year in range(end.year - 4, end.year + 1)
               for month in range(1, 13) if (year, month) <= (end.year, end.month)]
    return {
        "years": [years.get(y, dict(year=y, amount=0, awards=0, vendors=0, agencies=0))
                  for y in range(first, end.year + 1)],
        "months": [months.get(p, dict(period=p, amount=0, awards=0)) for p in periods],
    }


def _growing_businesses(conn: Connection) -> list[dict]:
    # Apply dollar limits only after identifying each vendor's actual endpoints.
    rows = conn.execute(text("""
        WITH history AS (
            SELECT vendor_id, base_obligation_date, obligation_amount, award_id, usa_generated_id,
                   min(base_obligation_date) OVER company AS first_date,
                   max(base_obligation_date) OVER company AS latest_date
            FROM awards
            WHERE vendor_id IS NOT NULL
            WINDOW company AS (PARTITION BY vendor_id)
        ), endpoints AS (
            SELECT vendor_id, first_date, latest_date, count(*) AS awards, sum(obligation_amount) AS total,
                   max(obligation_amount) FILTER (WHERE base_obligation_date = first_date) AS first_amount,
                   max(award_id) FILTER (WHERE base_obligation_date = first_date) AS first_award,
                   max(usa_generated_id) FILTER (WHERE base_obligation_date = first_date) AS first_id,
                   max(obligation_amount) FILTER (WHERE base_obligation_date = latest_date) AS latest_amount,
                   max(award_id) FILTER (WHERE base_obligation_date = latest_date) AS latest_award,
                   max(usa_generated_id) FILTER (WHERE base_obligation_date = latest_date) AS latest_id
            FROM history
            WHERE first_date < latest_date
            GROUP BY vendor_id, first_date, latest_date
            HAVING count(base_obligation_date) = count(*) AND count(obligation_amount) = count(*)
               -- No time of day is available to break ties on either endpoint.
               AND count(*) FILTER (WHERE base_obligation_date IN (first_date, latest_date)) = 2
        )
        SELECT v.canonical_name AS name, v.uei, e.awards, e.total,
               e.first_date, e.first_amount, e.first_award, e.first_id,
               e.latest_date, e.latest_amount, e.latest_award, e.latest_id
        FROM endpoints e JOIN vendors v ON v.id = e.vendor_id
        WHERE v.uei IS NOT NULL AND v.uei <> ''
          AND e.first_amount >= 50000 AND e.latest_amount < 300000
          AND e.latest_amount > e.first_amount
        ORDER BY e.first_amount, e.latest_amount DESC, v.uei
    """)).mappings()
    return [dict(row) for row in rows]


class GrowthIndex:
    """Keep one successful import per API worker, including an empty result."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._cached: tuple[datetime, dict] | None = None

    def get(self, conn: Connection) -> dict:
        # Read the version and the awards from the same repeatable-read snapshot.
        updated = _freshness(conn)
        cached = self._cached
        if cached and cached[0] == updated:
            return cached[1]
        with self._lock:
            # Another request may have populated the cache while we waited.
            if self._cached and self._cached[0] == updated:
                return self._cached[1]
            result = jsonable_encoder({"updated": updated, "rows": _growing_businesses(conn)})
            if updated and (self._cached is None or updated > self._cached[0]):
                self._cached = (updated, result)
            return result


@router.get("/growing-businesses")
def growing_businesses(request: Request, database: Db) -> dict:
    with _snapshot(database) as conn:
        return request.app.state.growth_index.get(conn)


@router.get("/market-dashboard")
def dashboard(database: Db) -> dict:
    with _snapshot(database) as conn:
        totals = conn.exec_driver_sql("""
            SELECT coalesce(sum(obligation_amount), 0) AS amount, count(*) AS awards,
                   count(DISTINCT vendor_id) AS vendors, count(DISTINCT awarding_agency_id) AS agencies,
                   min(base_obligation_date) AS start_date, max(base_obligation_date) AS end_date
            FROM awards
        """).mappings().one()
        history = _history(conn, totals.end_date) if totals.end_date else {"years": [], "months": []}
        agencies = conn.exec_driver_sql("""
            SELECT g.name, g.external_code AS code, coalesce(sum(a.obligation_amount), 0) AS amount,
                   count(*) AS awards FROM awards a JOIN agencies g ON g.id = a.awarding_agency_id
            GROUP BY g.id ORDER BY amount DESC, g.name, g.id LIMIT 10
        """).mappings()
        vendors = conn.exec_driver_sql("""
            SELECT v.canonical_name AS name, v.uei AS code, coalesce(sum(a.obligation_amount), 0) AS amount,
                   count(*) AS awards FROM awards a JOIN vendors v ON v.id = a.vendor_id
            GROUP BY v.id ORDER BY amount DESC, v.canonical_name, v.id LIMIT 10
        """).mappings()
        recent = conn.exec_driver_sql("""
            SELECT a.usa_generated_id AS id, a.award_id, v.canonical_name AS vendor, g.name AS agency,
                   a.base_obligation_date, a.obligation_amount, a.source_url
            FROM awards a LEFT JOIN vendors v ON v.id = a.vendor_id
            LEFT JOIN agencies g ON g.id = a.awarding_agency_id
            ORDER BY a.base_obligation_date DESC NULLS LAST, a.usa_generated_id LIMIT 10
        """).mappings()
        return jsonable_encoder({
            "totals": dict(totals), **history,
            "agencies": [dict(row) for row in agencies],
            "vendors": [dict(row) for row in vendors],
            "recent": [dict(row) for row in recent],
            "updated": _freshness(conn),
        })


@router.get("/awardees")
def awardees(database: Db, q: Annotated[str, Query(max_length=200)] = "") -> dict:
    term = " ".join(q.split()).casefold()
    if "\x00" in term:
        raise HTTPException(status_code=422, detail="Invalid search term")
    with _snapshot(database) as conn:
        rows = conn.execute(text("""
            SELECT v.canonical_name AS name, v.uei, coalesce(sum(a.obligation_amount), 0) AS amount,
                   count(*) AS awards, count(DISTINCT a.awarding_agency_id) AS agencies,
                   count(*) OVER () AS matches
            FROM vendors v JOIN awards a ON a.vendor_id = v.id
            WHERE strpos(v.normalized_name, :q) > 0 OR v.uei = upper(:q)
            GROUP BY v.id
            ORDER BY coalesce(v.uei = upper(:q), false) DESC, (strpos(v.normalized_name, :q) = 1) DESC,
                     amount DESC, v.canonical_name, v.id LIMIT 5
        """), {"q": term}).mappings().all()
        return jsonable_encoder({
            "count": rows[0].matches if rows else 0,
            "rows": [{key: value for key, value in row.items() if key != "matches"} for row in rows],
        })
