# FederalNext

[FederalNext](https://federalnext.com/) helps you find open federal IT and cybersecurity bids and see who won similar contracts. Bid notices come from SAM.gov and award records come from USAspending.

As of December 29, 2026, the [market dashboard](https://federalnext.com/market) listed **24,591 awards** issued by **66 agencies** to **3,964 distinct awardees**.

**Next.js · TypeScript · FastAPI · Python · PostgreSQL · Docker** &nbsp; [Architecture and benchmarks](docs/README.md)

![Market overview with award totals and a chart of cumulative obligations by original award year](docs/screenshots/market-overview.png)

*These screenshots show the December 27, 2026 version, before the project became FederalNext.*

## Bid research on mobile

Use **Open Opportunities** to filter bids by deadline or set-aside. **Recompete Radar** looks for new notices that might be related to contracts ending within 180 days. In the Medicare example below, the agency, industry code and three keywords match.

<p align="center">
  <a href="docs/screenshots/home-mobile.png"><img src="docs/screenshots/home-mobile.png" width="32%" alt="Mobile homepage with links to find opportunities and explore awards"></a>
  <a href="docs/screenshots/open-opportunities-mobile.png"><img src="docs/screenshots/open-opportunities-mobile.png" width="32%" alt="Open Opportunities showing 26 notices, deadline filters and two bids due the next day"></a>
  <a href="docs/screenshots/recompete-radar-mobile.png"><img src="docs/screenshots/recompete-radar-mobile.png" width="32%" alt="Recompete Radar matching a Medicare Part D contract to a possible follow-on notice on SAM.gov"></a>
</p>

## How the dashboard gets its data

Python workers refresh the data daily. FastAPI serves the Next.js dashboard with read-only queries to PostgreSQL. Browsing the dashboard doesn't count against either source's API quota.

- The [award worker](services/api/app/usaspending/daily.py) deduplicates overlapping searches by USAspending ID. The [daily publisher](ops/publish_market.psql) keeps newer revisions and checks counts and dollar totals before committing a batch.
- The [notice worker](services/api/app/sam/daily.py) caps requests and flags partial downloads. The [notice publisher](ops/publish_sam.psql) keeps previously seen notices active when a search is incomplete.
- The [dashboard query](services/api/app/api/routes/dashboard.py) groups obligations by the original award date. If an agency adds funding in 2026 to a 2020 award, the increase shows up in 2020. Historical coverage is incomplete, and the chart doesn't show when the money was spent.

## Try the data-quality test

This [test](services/api/tests/test_daily.py) checks that the importer rejects conflicting amounts for the same award and flags missing amounts. It runs without API keys or PostgreSQL.

Start in the repository root with a Python 3.12 virtual environment active.

```sh
cd services/api
python -m pip install -r requirements.lock
python -B -m unittest -v tests.test_daily.DailyTests.test_conflicting_or_invalid_awards_fail
```

## Deployment examples

The [Compose configuration](compose.yaml) and [systemd units](ops/) illustrate the deployment. They require a separately provisioned `govtracts_demo` database, the [Alembic schema](services/api/alembic/versions/), a `govtracts_owner` role and a `govtracts_reader` role with read access. The example units assume a checkout at `%h/govtracts`.

Runtime configuration stays outside Git. The example expects `POSTGRES_PASSWORD` in `private/db.env`, a read-only `DATABASE_URL` in `private/api.env` and `SAM_GOV_API_KEY` in `private/sam.env` for the notice worker only. The repository contains no database snapshot. Refresh scripts contact upstream APIs and write to PostgreSQL.
