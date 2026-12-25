# PostingTrail scale replay

Run from this directory in the designated development workspace. The bundle creates an on-demand Lakeflow Job on standard serverless compute. There is no schedule. It uses one Spark notebook task with sequential phase gates, keeping the cluster startup separate from measured processing. Source and result tables are separate from the 120-purchase application. Do not use the job against production tables.

## Reproduce

Use an authenticated Databricks CLI profile with permission to deploy jobs, run serverless notebooks, and create tables and views in workspace.reconiq.

```sh
export DATABRICKS_CONFIG_PROFILE=YOUR_PROFILE
databricks bundle validate
databricks bundle deploy
databricks bundle run scale
databricks bundle run scale --params mode=daily
```

The default verify mode processes 89 days, adds day 90, then repeats day 90. Daily mode only replays the last date. The deterministic generator simulates incremental deliveries. It does not connect to a live processor or maintain a streaming watermark. Business dates run from September 14 through December 12, 2026, with 1,200 purchase references per day. Amounts and merchant activity use skewed hash distributions. A five-day increase in missing postings tests detection.

## Dataset contract

| Object under workspace.reconiq | Grain and use |
|---|---|
| scale_bronze | One source event per business date and ID, including invalid events |
| scale_quarantine | Rejected source events with the first failed quality rule |
| scale_silver | Valid typed events with immutable IDs |
| scale_gold | One account, reference, merchant, currency and date group, including posting-only references and source evidence |
| scale_daily | Date and outcome counts and signed clearing and posting cents |
| scale_runs | Successful phase observations with run ID and timings, including retries |

All four event and matching tables use insert-only Delta MERGE. A rerun fills missing rows after an interrupted load. Old keys are immutable. A correction to an existing key or a change in matching logic needs a versioned rebuild. Single-writer concurrency is enforced per job. Each Delta table commits separately. Use the job status and validation checks before accepting a revision.

The batch implementation uses fixed exact-cent rules for this fixture. It handles split and combined entries, explicit linked reversals, ambiguous groups, partial settlements, duplicate candidates and unmatched records. It groups by business date and merchant as well as account, reference and currency. It does not apply the browser simulator's configurable grace periods or SLA rules. Exceptions do not create live cases.

## Monitoring

Run [verify.sql](verify.sql) in the SQL editor after verification. The final assertion returns null on success. Each phase checks per-day event conservation, signed source totals, match balance, deduplication and expected outcomes. The retry compares phase totals to the first delivery. Inspect failed tasks and logs in Lakeflow Jobs. The local [Data Platform screen](http://127.0.0.1:8765/#platform) reads aggregate results and successful phase timings only. It never starts the job.

Elapsed times include quality checks and Delta writes but exclude provisioning and the final metrics write. The rate uses all input events scanned, including existing rows during retry. Do not add overlapping phases. Query [usage.sql](usage.sql) when system billing data is available. Missing usage is unknown, not zero. A dollar estimate requires the applicable price per native unit.

For a machine-readable cross-check, run the following inside platform90. Supply the Lakeflow parent run ID. The script checks full table totals against the sum of the first two phases and compares the retry with the increment.

```sh
python3 audit.py --profile YOUR_PROFILE --warehouse YOUR_WAREHOUSE_ID --job-run YOUR_RUN_ID
```

The partial fixture creates two posting fragments, one third of the original rounded down and the residual after subtracting twice that third. For amounts exactly divisible by three the fragments are equal. Duplicate review takes precedence over partial classification. The second implementation in Engine 2.0 is exercised by the boundary regression test.

## Verified benchmark · December 14, 2026

[Audit output](benchmark.json) covers 216,530 unique source events, 90 invalid records and 108,090 reference groups including 90 posting-only references. Of these groups, 107,540 balanced and 550 remained for investigation. The five high-volume days have 21 missing postings each versus one on each other day.

The initial run stopped after writing the history because the test expectation did not account for 29 equal-fragment pairs. The corrected verification run reused those immutable rows. Its history measurement is a recovery scan, **not** a cold-load benchmark.

| Phase | Source events | Seconds | Events scanned per second |
|---|---:|---:|---:|
| 89-day recovery | 214,123 | 12.88 | 16,618 |
| New day | 2,407 | 12.98 | 185 |
| Same-day retry | 2,407 | 12.09 | 199 |

Total parent run duration including queue and startup was 237.85 seconds. This is one Free Edition observation. The billing query returned no rows at verification time, so DBU usage and monetary cost remain unmeasured.
