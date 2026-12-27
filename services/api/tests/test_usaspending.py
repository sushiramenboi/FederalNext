from datetime import date, datetime, timezone
from unittest.mock import MagicMock

import httpx
import pytest
from sqlalchemy import create_engine, select

from app.api.routes.market import _freshness
from app.core.config import Settings
from app.db.models import IngestionRun
from app.usaspending.client import UsaSpendingClient, UsaSpendingError
from app.usaspending.ingestion import UsaSpendingIngestion, normalize_name, parse_date, parse_decimal
from app.usaspending.preset import CYBER_IT_V1, as_public_dict


def settings() -> Settings:
    return Settings(database_url="postgresql+psycopg://test:password@db.invalid:5432/govtracts_test")


def test_cyber_it_preset_is_public_and_explicit() -> None:
    public = as_public_dict()

    assert public["id"] == "cyber-it-v1"
    assert "does not identify all cybersecurity spending" in str(public["disclaimer"])
    assert "541512" in public["rules"]["naics_codes"]
    assert "D310" in public["rules"]["psc_codes"]


def test_normalizers_handle_missing_and_valid_values() -> None:
    assert normalize_name("  Example   Vendor  ") == "example vendor"
    assert parse_date("2025-01-31") == date(2025, 1, 31)
    assert parse_date("not-a-date") is None
    assert parse_decimal("123.456") == parse_decimal("123.46")
    assert parse_decimal("bad") is None


@pytest.mark.parametrize("limit", [0, -1])
def test_invalid_page_limits_fail_before_writing(limit):
    engine = MagicMock()
    worker = UsaSpendingIngestion(engine, settings(), MagicMock())
    with pytest.raises(ValueError, match="max_pages"):
        worker.run(date(2026, 9, 1), date(2026, 9, 1), max_pages=limit)
    engine.begin.assert_not_called()


@pytest.mark.parametrize("limit,rows,status", [
    (1, [{"Award ID": "A"}], "partial"),
    (None, [], "partial"),
    (None, [{"Award ID": "A"}], "succeeded"),
])
def test_manual_import_cannot_advance_daily_freshness(limit, rows, status):
    engine = create_engine("sqlite:///:memory:")
    runs = IngestionRun.__table__
    runs.create(engine)
    client = MagicMock()
    client.iter_award_pages.return_value = [({}, {"results": rows})]
    worker = UsaSpendingIngestion(engine, settings(), client)
    worker._cache_response = MagicMock()
    worker._upsert_record = MagicMock(return_value=None)
    worker.run(date(2026, 9, 1), date(2026, 9, 1), max_pages=limit)
    with engine.begin() as conn:
        manual = conn.execute(select(runs)).one()
        assert manual.job_type != CYBER_IT_V1.identifier
        assert manual.status == status
        if status == "partial":
            assert manual.data_freshness_at is None
        assert _freshness(conn) is None
        prior = datetime(2026, 8, 31)
        conn.execute(runs.insert().values(source="usaspending", job_type=CYBER_IT_V1.identifier,
                                          status="succeeded", finished_at=prior))
        assert _freshness(conn) == prior


@pytest.mark.parametrize("nested", [True, False])
def test_award_upsert_preserves_codes(nested):
    codes = {"NAICS": "541512", "PSC": "D301"}
    row = {"generated_internal_id": "A", "Award ID": "A"}
    row.update({key: {"code": value} if nested else value for key, value in codes.items()})
    conn = MagicMock()
    worker = UsaSpendingIngestion(MagicMock(), settings(), MagicMock())
    worker._upsert_record(conn, row, datetime.now(timezone.utc))
    values = conn.execute.call_args.args[0].compile().params
    assert (values["naics_code"], values["psc_code"]) == ("541512", "D301")


def test_client_paginates_using_safe_request_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def post(self, _: str, json: dict[str, object]) -> httpx.Response:
            calls.append(json)
            page = int(json["page"])
            return httpx.Response(200, json={"results": [], "page_metadata": {"hasNext": page == 1}})

    monkeypatch.setattr(httpx, "Client", FakeClient)
    pages = list(UsaSpendingClient(settings()).iter_award_pages({"award_type_codes": ["A"]}, page_size=1))

    assert len(pages) == 2
    assert calls[0]["fields"]
    assert calls[0]["page"] == 1
    assert calls[1]["page"] == 2


def test_client_exposes_only_safe_http_status(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def post(self, *_: object, **__: object) -> httpx.Response:
            return httpx.Response(400, text="secret remote detail")

    monkeypatch.setattr(httpx, "Client", FakeClient)
    with pytest.raises(UsaSpendingError, match="http_400"):
        list(UsaSpendingClient(settings()).iter_award_pages({"award_type_codes": ["A"]}, page_size=1))
