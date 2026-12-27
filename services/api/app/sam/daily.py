"""Fetch SAM.gov v2 notices in a dedicated backend process without database access."""

import fcntl
import json
import os
import re
import sys
from collections import deque
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from app.sam import OPEN, UPCOMING
from app.usaspending.preset import CYBER_IT_V1 as PRESET

PACIFIC = ZoneInfo("America/Los_Angeles")
PAGE_SIZE = 1000
DAILY_LIMIT = 10
TYPES = {re.sub(r"[^a-z]", "", name.lower()): name for name in OPEN + UPCOMING}


class SamError(RuntimeError):
    """Only fixed, credential-free messages may cross the downloader boundary."""


def reserve(directory: Path, today: date) -> bool:
    # A named volume survives restarts. Charge each attempt before network I/O,
    # including timeouts and authentication failures. Never store the API key.
    with (directory / today.isoformat()).open("ab") as ledger:
        fcntl.flock(ledger, fcntl.LOCK_EX)
        if os.fstat(ledger.fileno()).st_size >= DAILY_LIMIT:
            return False
        ledger.write(b"1")
        ledger.flush()
        os.fsync(ledger.fileno())
        return True


def fetch(key: str, params: dict) -> dict:
    # No redirects, automatic retries or request logging. In particular, never
    # pass a URL, response body or upstream exception to a logger.
    connection = HTTPSConnection("api.sam.gov", timeout=45)
    try:
        query = urlencode({**params, "api_key": key})
        connection.request("GET", "/opportunities/v2/search?" + query, headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise SamError(f"SAM.gov returned HTTP {response.status}")
        return json.loads(response.read())
    except (OSError, HTTPException, ValueError):
        raise SamError("Could not read a SAM.gov page") from None
    finally:
        connection.close()


def clean(value: object, length: int) -> str | None:
    if isinstance(value, str) and value.strip().casefold() not in ("", "null"):
        return value.replace("\x00", "").strip()[:length]
    return None


def deadline(value: str | None) -> str | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        raise SamError("Unexpected SAM.gov deadline format") from None
    # SAM normally supplies an offset. Avoid inventing a time zone if absent.
    return stamp.astimezone(timezone.utc).isoformat() if stamp.tzinfo else None


def notice(row: dict) -> dict | None:
    ident = row.get("noticeId")
    if not isinstance(ident, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", ident):
        raise SamError("Invalid SAM.gov notice identity")
    kind = TYPES.get(re.sub(r"[^a-z]", "", (clean(row.get("type"), 128) or "").lower()))
    title = clean(row.get("title"), 1024)
    naics = clean(row.get("naicsCode"), 6)
    psc = clean(row.get("classificationCode"), 4)
    if not kind or not (naics in PRESET.naics_codes or psc in PRESET.psc_codes
                        or any(word in (title or "").casefold() for word in PRESET.keywords)):
        return None
    if not title:
        raise SamError("Missing SAM.gov notice title")
    try:
        posted = date.fromisoformat(row["postedDate"][:10])
    except (KeyError, ValueError, TypeError):
        raise SamError("Invalid SAM.gov posting date") from None
    place = row.get("placeOfPerformance") or {}
    state = place.get("state") if isinstance(place, dict) else None
    # Allowlist public fields. Response links may echo authenticated query strings.
    return dict(
        id=ident, title=title, kind=kind, naics=naics,
        number=clean(row.get("solicitationNumber"), 255),
        agency=clean(row.get("fullParentPathName") or row.get("department"), 2048),
        code=clean(row.get("fullParentPathCode"), 512),
        set_aside=clean(row.get("typeOfSetAsideDescription") or row.get("setAside"), 255),
        set_aside_code=clean(row.get("typeOfSetAside") or row.get("setAsideCode"), 32),
        posted=posted.isoformat(),
        deadline=deadline(clean(row.get("responseDeadLine") or row.get("responseDeadline")
                                or row.get("reponseDeadLine"), 64)),
        active=str(row.get("active")).lower() in ("yes", "true"),
        state=clean(state.get("code"), 2) if isinstance(state, dict) else None,
    )


def download(key: str, directory: Path) -> dict:
    if not key:
        raise SamError("Set SAM_GOV_API_KEY in private/sam.env before importing")
    started = datetime.now(PACIFIC)
    today = started.date()
    # Refresh the core IT codes over 30 days. The broader two-day search
    # also catches notices matching only the preset's PSC or title keywords.
    searches = deque((code, 0) for code in (*PRESET.naics_codes, None))
    totals: dict[str | None, int] = {}
    seen: dict[str | None, set[str]] = {}
    notices = {}
    pages = 0
    while searches:
        if datetime.now(PACIFIC).date() != today or not reserve(directory, today):
            break
        code, offset = searches.popleft()
        start = today - timedelta(days=29 if code else 1)
        params = dict(postedFrom=start.strftime("%m/%d/%Y"), postedTo=today.strftime("%m/%d/%Y"),
                      limit=PAGE_SIZE, offset=offset)
        if code:
            params["ncode"] = code
        data = fetch(key, params)
        pages += 1
        if not isinstance(data, dict) or type(data.get("totalRecords")) is not int:
            raise SamError("Unexpected SAM.gov response")
        total = data["totalRecords"]
        if totals.setdefault(code, total) != total:
            raise SamError("SAM.gov result count changed during pagination")
        rows = data.get("opportunitiesData", [] if total == 0 else None)
        if (not isinstance(rows, list) or len(rows) > PAGE_SIZE or total < 0
                or total < offset * PAGE_SIZE + len(rows)
                or data.get("offset", offset) != offset):
            raise SamError("Unexpected SAM.gov pagination")
        # Reconcile raw IDs per search. Overlap across searches is expected.
        ids = seen.setdefault(code, set())
        for row in rows:
            if not isinstance(row, dict):
                raise SamError("Unexpected SAM.gov notice")
            item = notice(row)
            ids.add(row["noticeId"])
            if item:
                notices[item["id"]] = item
        if offset * PAGE_SIZE + len(rows) < total:
            if len(rows) != PAGE_SIZE:
                raise SamError("Incomplete SAM.gov page")
            searches.append((code, offset + 1))
        elif len(ids) != total:
            raise SamError("SAM.gov distinct notice count mismatch")
    if not pages:
        raise SamError("SAM.gov daily request budget exhausted")
    result = dict(started=started.isoformat(), pages=pages, partial=bool(searches),
                  core_naics=PRESET.naics_codes, notices=list(notices.values()))
    if key in json.dumps(result):
        raise SamError("Rejected a SAM.gov response containing a credential")
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(download(os.environ.get("SAM_GOV_API_KEY", "").strip(), Path("/app/sam-quota"))))
    except SamError as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit("SAM.gov import failed")
