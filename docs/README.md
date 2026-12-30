# FederalNext

[FederalNext](https://federalnext.com/) combines federal IT and cybersecurity contract awards from USAspending with procurement notices from SAM.gov in one dashboard. A [shared filter](../services/api/app/usaspending/preset.py) selects industry codes (NAICS), product and service codes (PSC) and keywords. It can miss relevant records.

## How data reaches the dashboard

```mermaid
flowchart LR
    U[USAspending API] --> A[Python award worker]
    S[SAM.gov API] --> N[Python notice worker]
    A -->|JSON| P[Host publish scripts]
    N -->|JSON| P
    P -->|SQL| D[(PostgreSQL)]
    D --> F[FastAPI]
    F -->|JSON| W[Next.js]
```

Persistent systemd timers start two daily Docker Compose jobs. Times are Pacific.

1. **[USAspending at 5 AM](../services/api/app/usaspending/daily.py)** runs 26 overlapping searches with 100 awards per page. The worker splits date ranges at 10,000 matches and checks distinct counts against the API. It counts identical records once per `generated_internal_id` and rejects conflicting copies.
2. **[SAM.gov at 6 AM](../services/api/app/sam/daily.py)** requests up to 1,000 notices per page. Each completed search must return the reported number of distinct IDs, including notices outside the filter. The worker rejects changing totals, deduplicates across searches and flags unfinished searches as partial after 10 daily attempts.
3. **PostgreSQL** stages each batch in a transaction. The [award script](../ops/publish_market.psql) preserves newer revisions and reconciles counts and dollar totals before commit. The [notice script](../ops/publish_sam.psql) upserts notices and skips deactivating unseen notices on partial runs.
4. **[FastAPI](../services/api/app/api/routes/dashboard.py)** reads dashboard panels in one read-only, repeatable-read transaction. Each API worker caches the first vs. latest award comparison until the next successful daily refresh. Manual imports leave that timestamp unchanged. [Next.js](../apps/web/lib/api.ts) requests dashboard data with `no-store`.

[Docker Compose](../compose.yaml) keeps PostgreSQL and FastAPI on a private network. Only Next.js serves browser requests. In the deployed setup a reverse proxy forwards those requests. The public templates omit host-specific routing and credentials.

## Reading the chart

The [USAspending contract fields](https://github.com/fedspendingtransparency/usaspending-api/blob/master/usaspending_api/awards/v2/lookups/elasticsearch_lookups.py#L102-L141) map `Award Amount` to total obligations and `Base Obligation Date` to the original signing date. If an agency adds $25 in 2026 to a 2020 award, the chart assigns that increase to 2020. It cannot show when each obligation or payment occurred.

The refresh looks back 120 days from the last success, starting no earlier than September 1, 2026. Older awards with later activity can appear. Historical coverage is incomplete, and empty periods display $0.

A read-only check on December 26, 2026 found that all 23,272 distinct awards matched their stored source amounts and original dates. Of these, 12,660 predated the search window. The dashboard total included 47 awards before the yearly chart’s 2015 start and 1,409 before the monthly chart’s 2022 start.

## Run one data-quality test

From the repository root, in a fresh Python 3.12 virtual environment, install the API dependencies and run the [synthetic test](../services/api/tests/test_daily.py).

```sh
cd services/api
python -m pip install -r requirements.lock
python -B -m unittest -v tests.test_daily.DailyTests.test_conflicting_or_invalid_awards_fail
```

The test submits award `a` twice with conflicting amounts (`$100.01` and `$1.23`). It expects `inconsistent_award` to prevent a silent overwrite. Award `b` has a missing amount and must raise `invalid_award_fields`. A passing run reports `OK` without calling an API or database.

[GitHub Actions](../.github/workflows/ci.yml) runs the API tests excluding database integration. A separate job checks frontend types, runs ESLint and builds the production bundle.

## Dashboard performance

An earlier LAN benchmark on December 22, 2026 compared the dashboard before and after adding the first vs. latest award comparison. Both versions used 20,836 awards.

| Median browser timing | Before | After |
| --- | ---: | ---: |
| Time to first byte | 82 ms | 80 ms |
| First contentful paint | 120 ms | 120 ms |
| Browser load event | 174 ms | 172 ms |

Chromium made 96 sequential visits on warm servers, 24 per version at each viewport (1300 × 900 and 390 × 844). The load event can precede the comparison rows. These timings do not establish a speedup, concurrent capacity or public internet performance.
