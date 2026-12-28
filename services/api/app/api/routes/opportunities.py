"""Local snapshots for the Cyber/IT pipeline. Page views never consume SAM.gov quota."""

import re
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import Connection, text

from app.api.routes.dashboard import Db, _snapshot
from app.api.routes.market import _freshness
from app.sam import OPEN, UPCOMING

router = APIRouter(prefix="/v1", tags=["market"])
PACIFIC = ZoneInfo("America/Los_Angeles")
PAGE_SIZE = 15
View = Literal["open", "upcoming", "recompete"]


def _agency_name(path: str | None) -> str | None:
    if not path:
        return None
    agency = path.split(".")[0]
    if agency == "DEPT OF DEFENSE":
        return "Department of Defense"
    if agency == agency.upper():
        agency = re.sub(r"^(.+), DEPARTMENT OF( THE)?$", r"DEPARTMENT OF\2 \1", agency)
        agency = agency.title().replace(" Of ", " of ").replace(" The ", " the ").replace(" And ", " and ")
        agency = agency.replace(" Us ", " US ")
    return agency


def _notices(conn: Connection, now: datetime) -> list[dict]:
    results = conn.execute(text("""
        SELECT notice_id AS id, title, solicitation_number AS number, organization_path AS agency,
               CASE WHEN split_part(organization_path, '.', 1) = 'DEPT OF DEFENSE' THEN '097'
                    ELSE split_part(organization_code, '.', 1) END AS agency_code, opportunity_type AS kind,
               set_aside_label AS set_aside, set_aside_code, naics_code AS naics,
               posted_date AS posted, response_deadline AS deadline, place_of_performance_state AS state
        FROM opportunities
        WHERE active AND (response_deadline > :now OR
              (response_deadline IS NULL AND posted_date >= :start AND opportunity_type IN (:sources, :pre)))
        ORDER BY response_deadline NULLS LAST, posted_date DESC, notice_id
    """), dict(now=now, start=now.date() - timedelta(days=29), sources=UPCOMING[0], pre=UPCOMING[1]))
    notices = []
    for row in results.mappings():
        item = dict(row)
        if item["kind"] not in OPEN + UPCOMING:
            continue
        item["agency_name"] = _agency_name(item["agency"])
        deadline = item["deadline"]
        item["days"] = (deadline.astimezone(PACIFIC).date() - now.date()).days if deadline else None
        notices.append(item)
    return notices


# Ignore common procurement terms so a broad industry code alone cannot imply a follow-on.
GENERIC = set("with from this that have will shall under into other base year option award contract "
              "order task delivery services service support procurement purchase requirement requirements "
              "information technology department federal solicitation sources sought combined synopsis "
              "system systems management government notice proposal request based program "
              "through title project intent sole source".split())


def _terms(value: str | None) -> set[str]:
    return set(re.findall(r"[a-z][a-z0-9]{3,}", (value or "").lower())) - GENERIC


def _radar(conn: Connection, now: datetime, days: int, notices: list[dict]) -> list[dict]:
    # Compare only within the same top-level agency code and NAICS.
    index = defaultdict(list)
    for item in notices:
        if item["agency_code"] and item["naics"]:
            index[item["agency_code"], item["naics"]].append((_terms(item["title"]), item))

    rows = conn.execute(text("""
        SELECT a.usa_generated_id AS id, a.award_id AS number, a.description AS title,
               a.naics_code AS naics, a.end_date AS end_date, a.obligation_amount AS amount,
               v.canonical_name AS vendor, g.name AS agency, g.external_code AS agency_code
        FROM awards a LEFT JOIN vendors v ON v.id=a.vendor_id
        LEFT JOIN agencies g ON g.id=a.awarding_agency_id
        WHERE a.end_date BETWEEN :today AND :last
        ORDER BY a.end_date, a.obligation_amount DESC NULLS LAST, a.usa_generated_id
    """), {"today": now.date(), "last": now.date() + timedelta(days=days)})
    awards = []
    for row in rows.mappings():
        award = dict(row)
        award["days"] = (row.end_date - now.date()).days
        # Broad pairs like "health center" occur on unrelated contracts.
        # Require at least half of the title's keywords and three distinct terms.
        best = 2
        candidates = index.get((row.agency_code, row.naics), ())
        award_terms = _terms(row.title) if candidates else set()
        for terms, item in candidates:
            common = terms & award_terms
            if len(common) > best and len(common) * 2 >= len(terms):
                best = len(common)
                award["related"] = dict(id=item["id"], title=item["title"], terms=sorted(common))
        awards.append(award)
    return awards


def _matches(item: dict, q: str, flagged: bool, radar: bool) -> bool:
    if flagged:
        if radar and not item.get("related"):
            return False
        if not radar:
            aside = item["set_aside_code"] or item["set_aside"] or ""
            if aside.upper() in ("", "NONE", "N/A", "NO SET ASIDE USED", "NO SET-ASIDE USED"):
                return False
            if "sole source" in (item["set_aside"] or "").lower():
                return False
    if not q:
        return True
    fields = ("number", "title", "naics", "vendor", "agency", "agency_name", "state", "set_aside", "set_aside_code", "kind")
    return q in " ".join(str(item.get(field) or "") for field in fields).casefold()


@router.get("/opportunities")
def opportunities(database: Db, view: View, q: Annotated[str, Query(max_length=150)] = "",
                  days: Annotated[int | None, Query(ge=1, le=180)] = None,
                  flagged: bool = False, page: Annotated[int, Query(ge=1, le=100000)] = 1) -> dict:
    now = datetime.now(PACIFIC)
    radar = view == "recompete"
    term = " ".join(q.split()).casefold()
    if "\x00" in term:
        raise HTTPException(status_code=422, detail="Invalid search term")
    with _snapshot(database) as conn:
        run = conn.exec_driver_sql("""
            SELECT status, finished_at FROM ingestion_runs
            WHERE source='sam.gov' AND status IN ('succeeded', 'partial')
            ORDER BY finished_at DESC NULLS LAST LIMIT 1
        """).mappings().first()
        notices = _notices(conn, now) if run else []
        awards_updated = _freshness(conn) if radar else None
        if radar:
            items = _radar(conn, now, days or 180, notices)
        else:
            kinds = OPEN if view == "open" else UPCOMING
            items = [n for n in notices if n["kind"] in kinds
                     and (days is None or (n["days"] is not None and n["days"] <= days))]
            if view == "upcoming":
                items.sort(key=lambda n: n["posted"] or datetime.min.date(), reverse=True)
    items = [item for item in items if _matches(item, term, flagged, radar)]
    total = len(items)
    page = min(page, max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE))
    offset = (page - 1) * PAGE_SIZE
    return jsonable_encoder(dict(
        count=total, page=page, page_size=PAGE_SIZE, rows=items[offset:offset + PAGE_SIZE],
        agencies=len({(r["agency"] or "").split(".")[0] for r in items if r["agency"]}),
        soon=sum(r["days"] is not None and r["days"] <= (30 if radar else 7) for r in items),
        sam_updated=run["finished_at"] if run else None, partial=bool(run and run["status"] == "partial"),
        awards_updated=awards_updated,
    ))
