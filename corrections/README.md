# Late and corrected files

A posting file arrives three hours late. Two days later the bank corrects an amount and withdraws a duplicate. This pipeline updates only the affected purchases, and can still show what the team believed before each file arrived.

It is separate from the [90-day benchmark](../platform90/README.md), whose Gold table is insert-only. There, a late posting reaches Silver but the result stays `missing` and the job's checks fail. The app's transaction page shows the history as **What we knew, and when**.

## The story

`TXN-104829` is one $849.99 purchase. Each row is a file, in arrival order (UTC).

| Received | File | Decision |
|---|---|---|
| Dec 12, 14:00 | Clearing only. No posting manifest | Blocked |
| Dec 12, 16:00 | Manifest says the posting file is empty | Missing posting |
| Dec 12, 17:30 | The late posting, with a new manifest | Exact |
| Dec 12, 19:00 | The same file again | Exact, no change recorded |
| Dec 14, 15:00 | Corrections to two other purchases | Exact, not recalculated |

`believed_at(spark, prefix, time)` returns the decisions as they stood at any of those times.

## How it works

```mermaid
flowchart LR
    F[Files] -->|Auto Loader| B[Bronze<br/>raw lines]
    B --> Q[Quarantine]
    B --> E[Events and manifests<br/>every revision]
    E --> K[Affected purchases]
    K --> R[Results<br/>known_from, known_to]
```

- **Revisions decide, not arrival order.** The highest revision of an event wins, so an old one arriving late changes nothing.
- **A purchase is recalculated for one of three reasons:** one of its records changed, its batch became verified or unverified, or its posting cutoff passed. When a correction moves a record, both purchases are recalculated.
- **Conflicts go to a person.** Two different payloads with the same event ID and revision give `Source conflict`, and the batch stays unverified.
- **Retries are safe.** A file is marked processed only after its results are saved.

## What is tested

| Test | What it proves |
|---|---|
| `test_story` | The story above through real files and streaming ingestion, including how many purchases each file recalculates |
| `test_rules` | The SQL rules agree with the original Python engine on 3,000 random purchases covering all 15 outcomes |
| `test_order` | Shuffled and repeated records, corrections, moves and withdrawals reach the answer computed separately in plain Python |
| `test_retry` | Runs stopped at four different points recover with the right history |

`audit()` runs after every job. It compares the incremental results with a full rebuild, checks that history doesn't overlap, and balances row counts and cents against the source events.

Run a suite with Python 3.12. No Databricks account is needed. The first run downloads Spark, Delta and a small Java runtime.

```sh
cd corrections/tests
uv run --python 3.12 --with-requirements ../requirements-test.txt python -m unittest test_story
```

## Scale check

`tests/scale_check.py` loads 108,000 purchases, then delivers one late posting. One run on a laptop with local Spark, while other tests were running:

| Step | Purchases recalculated | Seconds |
|---|---:|---:|
| Full load | 108,000 | 35.6 |
| One late posting | 1 | 17.8 |

The recalculation is small, but the run still scans tables to find what changed, so the time doesn't fall in proportion. These aren't Databricks timings.

## Run it on Databricks

**Verified December 25, 2026.** The demo ran on serverless compute with Auto Loader in about four and a half minutes, including startup. All five files were processed, the audit passed, and the history matched the local test. In the local app, the timeline agreed with all three snapshots for each of the four story purchases. `mode=process` and larger volumes haven't been run on Databricks. The local tests use open-source Spark and Delta, with Spark's file stream in place of Auto Loader.

The schema `workspace.reconiq` must exist. The bundle creates one volume and one unscheduled serverless job. Choose your own profile.

```sh
cd corrections
databricks bundle validate --profile YOUR_PROFILE
databricks bundle deploy --profile YOUR_PROFILE
databricks bundle run corrections --params mode=demo,dataset=replay --profile YOUR_PROFILE
```

`dataset` names the tables (`corrections_replay_...`) and the landing folder. The app reads `replay`. `mode=demo` runs once per dataset name. `mode=process` handles whatever is in that dataset's `incoming` folder.

App users need `SELECT` on `workspace.reconiq.corrections_replay_results`. The four story purchases use the same identifiers and amounts as the [issuer replay](../data-generator/README.md). If the two ever disagree, the page shows a warning.

## Limits

- One writer per table prefix. The job allows one run at a time.
- Files must have new names. Auto Loader ignores a changed file with an old name.
- Sources must provide stable event IDs and increasing revision numbers.
- USD only, with the default matching rules. All data is synthetic.
