from datetime import date, datetime
import json
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit

import pytest

from app.api.routes.opportunities import PACIFIC, _matches, _radar, opportunities
from app.sam import daily


def record(**overrides):
    fields = dict(noticeId="abc123", title="Secure endpoint monitoring", naicsCode="541512",
                  type="Solicitation", postedDate="2026-12-20", active="Yes",
                  fullParentPathName="AGENCY.OFFICE", fullParentPathCode="123.456",
                  responseDeadLine="2027-01-10T12:00:00-05:00",
                  description="https://api.sam.gov/?api_key=DO_NOT_PERSIST",
                  placeOfPerformance={"state": {"code": "WA"}})
    return {**fields, **overrides}


def test_safe_fetch(monkeypatch, caplog, capsys):
    connection = MagicMock()
    response = connection.getresponse.return_value
    response.status = 200
    response.read.return_value = b'{"totalRecords":0}'
    factory = MagicMock(return_value=connection)
    monkeypatch.setattr(daily, "HTTPSConnection", factory)
    key = "DO_NOT_PERSIST+%="
    assert daily.fetch(key, {"limit": 1000}) == {"totalRecords": 0}
    factory.assert_called_once_with("api.sam.gov", timeout=45)
    method, path = connection.request.call_args.args
    assert method == "GET" and urlsplit(path).path == "/opportunities/v2/search"
    assert parse_qs(urlsplit(path).query) == {"limit": ["1000"], "api_key": [key]}
    for status in (302, 403, 429, 500):
        response.status = status
        with pytest.raises(daily.SamError) as error:
            daily.fetch(key, {})
        assert str(error.value) == f"SAM.gov returned HTTP {status}"
    connection.request.side_effect = TimeoutError(key)
    with pytest.raises(daily.SamError) as error:
        daily.fetch(key, {})
    assert key not in str(error.value) + caplog.text + str(capsys.readouterr())
    assert connection.close.call_count == 6


@pytest.mark.parametrize("kind, expected", [
    ("Solicitation", "Solicitation"), ("Combined Synopsis/Solicitation", "Combined Synopsis/Solicitation"),
    ("Pre-Solicitation", "Presolicitation"), ("Sources Sought", "Sources Sought"),
])
def test_normalization(kind, expected):
    row = daily.notice(record(type=kind))
    assert row["kind"] == expected and row["active"] and row["state"] == "WA"
    assert row["deadline"] == "2027-01-10T17:00:00+00:00"
    assert "DO_NOT_PERSIST" not in json.dumps(row)
    assert daily.notice(record(active="No"))["active"] is False
    assert daily.notice(record(type=kind, responseDeadLine=None, reponseDeadLine="2027-01-10T17:00:00Z")) == row


def test_preset_and_malformed_notices():
    assert daily.notice(record(type="Award Notice")) is None
    assert daily.notice(record(naicsCode=None)) is None
    assert daily.notice(record(naicsCode=None, classificationCode="D310"))
    assert daily.notice(record(naicsCode="999999", title="Cybersecurity analysis"))
    with pytest.raises(daily.SamError):
        daily.notice(record(noticeId="../unsafe"))
    with pytest.raises(daily.SamError):
        daily.notice(record(responseDeadLine="invalid"))


def test_request_budget_survives_failures_and_reruns(tmp_path, monkeypatch):
    client = MagicMock(side_effect=daily.SamError("failed"))
    monkeypatch.setattr(daily, "fetch", client)
    with pytest.raises(daily.SamError, match="SAM_GOV_API_KEY"):
        daily.download("", tmp_path)
    assert not list(tmp_path.iterdir())
    for _ in range(10):
        with pytest.raises(daily.SamError, match="failed"):
            daily.download("DO_NOT_PERSIST", tmp_path)
    with pytest.raises(daily.SamError, match="budget"):
        daily.download("DO_NOT_PERSIST", tmp_path)
    assert client.call_count == 10
    assert daily.reserve(tmp_path, date(2099, 1, 1))


def test_deduplication_dates_and_pagination(tmp_path, monkeypatch):
    client = MagicMock(return_value={"totalRecords": 1, "opportunitiesData": [record()]})
    monkeypatch.setattr(daily, "fetch", client)
    result = daily.download("DO_NOT_PERSIST", tmp_path)
    assert len(result["notices"]) == 1 and not result["partial"]
    assert "DO_NOT_PERSIST" not in json.dumps(result)
    requests = [call.args[1] for call in client.call_args_list]
    assert {r["ncode"] for r in requests if "ncode" in r} == set(daily.PRESET.naics_codes)
    for request in requests:
        assert request["limit"] == 1000 and request["offset"] == 0
        start, end = [datetime.strptime(request[k], "%m/%d/%Y") for k in ("postedFrom", "postedTo")]
        assert (end - start).days == (29 if "ncode" in request else 1)


@pytest.mark.parametrize("first_total,last_id", [(2, "a"), (3, "b")])
def test_inconsistent_pages_cannot_complete_search(tmp_path, monkeypatch, first_total, last_id):
    monkeypatch.setattr(daily, "PAGE_SIZE", 1)

    def fetch(_, params):
        if params.get("ncode") != daily.PRESET.naics_codes[0]:
            return {"totalRecords": 0}
        if params["offset"] == 0:
            return {"totalRecords": first_total, "opportunitiesData": [record(noticeId="a")]}
        return {"totalRecords": 2, "opportunitiesData": [record(noticeId=last_id)]}

    monkeypatch.setattr(daily, "fetch", fetch)
    with pytest.raises(daily.SamError, match="SAM.gov"):
        daily.download("DO_NOT_PERSIST", tmp_path)


def test_search_counts_raw_ids_before_filtering(tmp_path, monkeypatch):
    monkeypatch.setattr(daily, "PAGE_SIZE", 1)
    rows = [record(), record(noticeId="other", type="Award Notice")]

    def fetch(_, params):
        if params.get("ncode") != daily.PRESET.naics_codes[0]:
            return {"totalRecords": 0}
        return {"totalRecords": 2, "opportunitiesData": [rows[params["offset"]]]}

    monkeypatch.setattr(daily, "fetch", fetch)
    result = daily.download("DO_NOT_PERSIST", tmp_path)
    assert not result["partial"]
    assert [n["id"] for n in result["notices"]] == ["abc123"]


def test_partial_when_pages_exceed_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(daily, "PAGE_SIZE", 1)
    client = MagicMock(return_value={"totalRecords": 12, "opportunitiesData": [record()]})
    monkeypatch.setattr(daily, "fetch", client)
    result = daily.download("DO_NOT_PERSIST", tmp_path)
    assert result["partial"] and result["pages"] == 10
    assert client.call_args.args[1]["offset"] == 1


def test_no_authenticated_payload_is_published(tmp_path, monkeypatch):
    monkeypatch.setattr(daily, "fetch", lambda *_: {"totalRecords": 1,
                        "opportunitiesData": [record(title="DO_NOT_PERSIST")]})
    with pytest.raises(daily.SamError, match="credential"):
        daily.download("DO_NOT_PERSIST", tmp_path)


def test_radar_requires_agency_industry_and_shared_terms():
    conn = MagicMock()
    award = dict(title="Secure endpoint monitoring services", agency_code="123", naics="541512",
                 end_date=date(2027, 1, 1))
    # Use a dict-like row with attribute access, like SQLAlchemy RowMapping.
    class Row(dict):
        __getattr__ = dict.__getitem__

    conn.execute.return_value.mappings.return_value = [Row(award)]
    base = dict(id="n", agency_code="123", naics="541512", title="Secure endpoint monitoring")
    now = datetime(2026, 12, 31, tzinfo=PACIFIC)
    for changes in (dict(agency_code="124"), dict(naics="541511"), dict(title="Endpoint monitoring services"),
                    dict(title="Secure endpoint monitoring analytics hardware infrastructure hosting")):
        assert "related" not in _radar(conn, now, 30, [{**base, **changes}])[0]
    row = _radar(conn, now, 30, [base])[0]
    assert row["days"] == 1 and row["related"]["terms"] == ["endpoint", "monitoring", "secure"]
    assert _matches(row, "endpoint", True, True)


def test_pending_snapshot_does_not_query_sam_or_assume_success():
    db = MagicMock()
    conn = db.engine.connect.return_value.__enter__.return_value
    conn.exec_driver_sql.return_value.mappings.return_value.first.return_value = None
    result = opportunities(db, "open")
    assert not result["rows"] and result["sam_updated"] is None
    conn.execute.assert_not_called()


def test_notice_views_and_set_asides():
    db = MagicMock()
    conn = db.engine.connect.return_value.__enter__.return_value
    today = datetime.now(PACIFIC)
    conn.exec_driver_sql.return_value.mappings.return_value.first.return_value = {
        "status": "partial", "finished_at": today,
    }
    base = dict(title="Monitoring", posted=today.date(), agency="VETERANS AFFAIRS, DEPARTMENT OF.OFFICE",
                deadline=today, set_aside_code="SBA", set_aside="Small Business Set Aside")
    conn.execute.return_value.mappings.return_value = [
        dict(base, id="open", kind="Solicitation"),
        dict(base, id="upcoming", kind="Sources Sought", deadline=None),
        dict(base, id="combined", kind="Combined Synopsis/Solicitation", set_aside_code="NONE"),
        dict(base, id="pre", kind="Presolicitation", set_aside_code="8AN", set_aside="8(a) Sole Source"),
    ]
    result = opportunities(db, "open", q="department of veterans affairs", flagged=True)
    assert result["partial"] and [r["id"] for r in result["rows"]] == ["open"]
    assert opportunities(db, "open")["count"] == 2
    assert opportunities(db, "upcoming")["count"] == 2
    assert opportunities(db, "upcoming", flagged=True)["rows"][0]["id"] == "upcoming"
    assert opportunities(db, "upcoming", days=14)["count"] == 1
