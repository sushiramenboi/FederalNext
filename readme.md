# Govtracts

Govtracts helps users compare federal Cyber/IT contract awards and find procurement notices. Python workers collect USAspending and SAM.gov data. PostgreSQL stores validated batches, FastAPI serves read-only dashboard queries, and Next.js presents the results.

**[Explore the architecture, data coverage and measured performance](docs/README.md)**

## Follow a record

- The [award worker](services/api/app/usaspending/daily.py) reconciles overlapping searches by award ID. The [publisher](ops/publish_market.psql) checks counts and dollar totals before committing a batch.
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
