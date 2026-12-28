# Govtracts

Govtracts pairs USAspending awards with SAM.gov notices so cybersecurity and IT vendors can see who won federal contracts, find open bids and spot possible follow-on work.

**Next.js · TypeScript · FastAPI · Python · PostgreSQL · Docker** &nbsp; [Architecture and benchmarks](docs/README.md)

![Govtracts market overview with award totals and a chart of cumulative obligations by original award year](docs/screenshots/market-overview.png)

The December 27, 2026 snapshot covers **23,487 awards** to **3,887 awardees** across **66 agencies**.

## Bid research on mobile

**Open Opportunities** filters bids by deadline and set-aside. **Recompete Radar** looks for notices related to contracts ending within 180 days. Here it flags a possible follow-on to a Medicare contract based on a shared agency, industry code and three keywords.

<p align="center">
  <a href="docs/screenshots/home-mobile.png"><img src="docs/screenshots/home-mobile.png" width="32%" alt="Govtracts mobile homepage with links to find opportunities and explore awards"></a>
  <a href="docs/screenshots/open-opportunities-mobile.png"><img src="docs/screenshots/open-opportunities-mobile.png" width="32%" alt="Open Opportunities showing 26 notices, deadline filters and two bids due the next day"></a>
  <a href="docs/screenshots/recompete-radar-mobile.png"><img src="docs/screenshots/recompete-radar-mobile.png" width="32%" alt="Recompete Radar matching a Medicare Part D contract to a possible follow-on notice on SAM.gov"></a>
</p>

## How the dashboard gets its data

Python workers refresh both sources daily. FastAPI serves read-only queries from PostgreSQL, so browsing the Next.js dashboard uses no upstream API quota.

- The [award worker](services/api/app/usaspending/daily.py) deduplicates overlapping searches by USAspending ID. The [daily publisher](ops/publish_market.psql) keeps newer revisions and checks counts and dollar totals before committing a batch.
- The [notice worker](services/api/app/sam/daily.py) caps requests and flags partial downloads. The [notice publisher](ops/publish_sam.psql) keeps previously seen notices active when a search is incomplete.
- The [dashboard query](services/api/app/api/routes/dashboard.py) groups each award’s cumulative obligations by its original date. Later changes count toward that date. Coverage is incomplete, so the chart cannot measure spending within each period.

## Try the data-quality test

From the repository root with Python 3.12 and an activated virtual environment, run

```sh
cd services/api
python -m pip install -r requirements.lock
python -B -m unittest -v tests.test_daily.DailyTests.test_conflicting_or_invalid_awards_fail
```

The [test](services/api/tests/test_daily.py) checks conflicting copies of an award and a missing amount. It runs in memory without API credentials or PostgreSQL.

## Deployment examples

The [Compose configuration](compose.yaml) and [systemd units](ops/) illustrate the deployment. They require a separately provisioned `govtracts_demo` database, the [Alembic schema](services/api/alembic/versions/), a `govtracts_owner` role and a `govtracts_reader` role with read access. The example units assume a checkout at `%h/govtracts`.

Runtime configuration stays outside Git. The example expects `POSTGRES_PASSWORD` in `private/db.env`, a read-only `DATABASE_URL` in `private/api.env` and `SAM_GOV_API_KEY` in `private/sam.env` for the notice worker only. The repository contains no database snapshot. Refresh scripts contact upstream APIs and write to PostgreSQL. The test above runs independently.
