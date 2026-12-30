<h1 align="center"><img src="docs/product/header.svg" alt="PostingTrail: a $245 purchase with two postings is ambiguous until a later correction withdraws one, and both decisions are kept" width="100%"></h1>

<p align="center">
  <b>Investigate card payment exceptions, from the first unmatched record to an independent review.</b><br>
  Authorization, clearing, posting and policy evidence in one place, built on Databricks.
</p>

<p align="center">
  <a href="https://github.com/sidbhaumik/postingtrail/actions/workflows/checks.yml"><img src="https://github.com/sidbhaumik/postingtrail/actions/workflows/checks.yml/badge.svg?branch=main" alt="PostingTrail checks"></a>
</p>

<p align="center">
  <a href="https://sidbhaumik.github.io/postingtrail/app/"><img src="docs/product/try.svg" alt="Try it in your browser" height="52"></a><br>
  <sub>Nothing to install. Synthetic data only.</sub>
</p>

<p align="center">
  <a href="https://sidbhaumik.github.io/postingtrail/"><b>▶ Watch the demo</b></a> · <a href="#run-it-on-your-computer">Run it offline</a> · <a href="#quick-start">Quick start</a> · <a href="docs/product/demo.md">Guided walkthrough</a> · <a href="hosted/README.md">Hosted deployment</a>
</p>

## See it work

<a href="https://sidbhaumik.github.io/postingtrail/"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/product/demo.jpg"><img src="docs/product/demo.gif" alt="An analyst opens an unmatched $245 purchase, reviews its timeline and the AI draft, and a separate reviewer approves the case" width="100%"></picture></a>

This preview plays at double speed. [Watch the one-minute video](https://sidbhaumik.github.io/postingtrail/) with captions and playback controls.

## Did the customer pay twice?

A $245 purchase clears once at Summit Outfitters. Two posting records each show $245. How should an analyst answer the customer?

1. **Trace the purchase.** Transaction 360° shows both posting references and whether the full batch arrived.
2. **Check the procedure.** Policy `OPS-206` requires the analyst to preserve both references and ask payment operations to verify the link. The amounts alone cannot establish a duplicate charge.
3. **Review the evidence.** The investigation agent drafts a cited explanation. If the AI judges disagree, the draft stays on hold. A separate human reviewer can return or approve the analyst’s submission.

> **Demo release · Synthetic data only.** PostingTrail does not move money or confirm customer impact.

## Try it in one minute

**[Open PostingTrail in your browser](https://sidbhaumik.github.io/postingtrail/app/)** and follow the $245 purchase from the evidence to an independent approval. The app's own Python code runs inside the page on saved Databricks results. Your changes stay in that tab and disappear when you reload.

**Browsers:** tested in Chrome and Edge, and in WebKit, the engine Safari uses. Firefox hasn't been tested. If the demo doesn't start, [watch the video](https://sidbhaumik.github.io/postingtrail/) or run it on your computer.

### Run it on your computer

No Databricks account, API key or packages needed. You need Git and Python 3.11 or later.

```sh
git clone https://github.com/sidbhaumik/postingtrail.git
cd postingtrail
python3 demo/server.py
```

Your browser opens at `http://localhost:8780`. The [offline demo](demo/README.md) runs PostingTrail's own matching, reporting and validation code on saved Databricks results. AI answers are recordings of real runs.

The app opens on the four screens an investigator needs:

**Exceptions** (what did not match) → **Transaction 360°** (the evidence, and when it changed) → **Investigation agent** (a cited draft) → **Cases** (independent review)

Matching rules, executive figures, fraud signals and platform pages are under **More**.

## Why late data is hard

Posting files arrive late, arrive twice and get corrected days later. An answer that was right on Monday can be wrong by Wednesday, and an investigator still has to explain Monday's decision.

- **Order can't be trusted.** An old revision can arrive after a new one. The highest revision wins, whatever order the files arrive in.
- **History can't be overwritten.** Each result records when it became known and when it was replaced, so you can ask what the team believed at any time.
- **One late file shouldn't redo everything.** Only the affected purchases are recalculated. A correction that moves a record affects two of them.
- **Jobs stop halfway.** A file is marked processed only after its results are saved, so a retry can't skip it or count it twice.

[How the pipeline works](corrections/README.md)

## What's proven

| Question | Result | Evidence |
| --- | --- | --- |
| Do the SQL matching rules agree with a separate Python engine? | Yes, on 3,000 random purchases covering all 15 outcomes | [Test](corrections/tests/test_rules.py) |
| Does arrival order change the answer? | No. Shuffled, repeated, moved and withdrawn records reach the same result | [Test](corrections/tests/test_order.py) |
| Does a stopped run recover? | Yes, from four different stopping points, with the right history | [Test](corrections/tests/test_retry.py) |
| How much does one late posting recalculate? | 1 of 108,000 purchases, on local Spark. The run still scans the tables | [Scale check](corrections/README.md#scale-check) |
| Does it run on Databricks? | Yes. All five story files were processed, and the results matched a full rebuild | [Run details](corrections/README.md#run-it-on-databricks) |

The first three run on every push. All data is synthetic, and the correction pipeline hasn't been run at large volume on Databricks.

## How good is the AI?

The agent drafts an explanation with citations. Two models then judge whether the evidence supports each claim. If they disagree, the draft is held for a person.

| Check | Result |
| --- | --- |
| False or unsupported claims that both judges approved | **0 of 72** |
| Claims where both judges gave the right verdict | **94 of 108** (87%) |
| Claims where the judges disagreed | 10 of 108 |
| Right policy ranked first, or in the top three | 10 of 12, and 12 of 12 |
| Answers that cited the expected policy | 6 of 6 |

**What this doesn't show.** The questions and claims are synthetic, and no outside expert has checked the expected answers. The judge results score the judges, not the agent's own drafts. The project's release check requires all 108 verdicts to be right, so the judges **don't pass it yet**. Two rewrites of their instructions didn't raise the score.

[Saved votes](prototype/focused.json) · [How judging works](hosted/README.md#semantic-groundedness) · [Judge calibration](hosted/README.md#judge-calibration)

## Quick start

| Your goal | Start here |
| --- | --- |
| Try the app without Databricks | [Open it in your browser](https://sidbhaumik.github.io/postingtrail/app/), or run the [offline demo](#run-it-on-your-computer). |
| Explore without installing anything | Read the [demo walkthrough](docs/product/demo.md) and [two-account rehearsal](docs/product/rehearsal.md). |
| Run tests without Databricks | Clone the repository below, then jump to [developer checks](#developer-checks). |
| Investigate synthetic transactions locally | Follow steps 1–3. The web server runs on your machine and reads data from Databricks. |
| Deploy for a team | Follow the [Databricks Apps guide](hosted/README.md) for identity, SQL permissions and Lakebase. |

### 1. Clone the repository

Use Git and a Bash or Zsh terminal. Run the remaining commands from the repository root.

```sh
git clone https://github.com/sidbhaumik/postingtrail.git
cd postingtrail
```

### 2. Prepare the synthetic replay

You need [uv](https://docs.astral.sh/uv/), Python 3.12, an authenticated Databricks CLI profile and a SQL warehouse ID. Use a development workspace with serverless Spark access and permission to create the schema and replay objects in `workspace.reconiq`. Compute can consume workspace quota.

List your profiles, then replace both example values with your own. Keep the same terminal open for step 3.

```sh
databricks auth profiles
export DATABRICKS_CONFIG_PROFILE="YOUR_PROFILE"
export RECONIQ_WAREHOUSE_ID="YOUR_WAREHOUSE_ID"
```

If the default replay already exists, skip generation and run the [validation query](data-generator/README.md#try-the-investigation-in-the-sql-editor). Otherwise, create it once.

```sh
uv run --python 3.12 --with 'databricks-connect==17.3.*' data-generator/generate.py \
  --profile "$DATABRICKS_CONFIG_PROFILE"
```

Keep the defaults of **120 purchases and seed 42**. The local app reads three snapshots of those same purchases from `v1_n120_s42`. Larger benchmark datasets use a different path.

### 3. Start the local app

Your profile needs warehouse access and read permission on the replay’s Gold and Silver objects. The first investigation needs no PostgreSQL database or model endpoint.

```sh
uv run --python 3.12 --with-requirements prototype/requirements.txt prototype/server.py \
  --profile "$DATABRICKS_CONFIG_PROFILE" \
  --warehouse "$RECONIQ_WAREHOUSE_ID"
```

Open [PostingTrail on localhost](http://127.0.0.1:8765). Keep the server on a trusted machine because local requests share your CLI identity. Stop it with **Ctrl+C**.

## Your first investigation

Search for `TXN-104829`, press **Enter** and open the transaction. Use the run selector to compare the same purchase at three points in the day.

| Snapshot | What you should see | Assigned policy |
| --- | --- | --- |
| Run 01 | The posting manifest is missing. Delivery is unverified. | `DATA-204` |
| Run 02 | The batch is verified and contains zero postings. | `OPS-203` |
| Run 03 | The corrected delivery contains the posting. | `OPS-101` |

Next, search for `TXN-104831` to investigate the two $245 candidates from the opening example.

**What we knew, and when** on the transaction page lists every decision made about a purchase, including those changed later by a late or corrected file. It covers `TXN-104829`, `TXN-104830`, `TXN-104831` and `TXN-104833`, and needs the [corrections demo](corrections/README.md#run-it-on-databricks). Without it, the rest of the page works as before.

<details>
<summary>Having trouble getting started?</summary>

- **Snapshot unavailable** — Confirm the CLI profile and warehouse belong to the same workspace. Run the [replay checks](data-generator/validate.sql) and verify you generated the default dataset. The app has no offline transaction fallback.
- **Policy search or Copilot unavailable** — The assigned policy comes from the replay. Semantic search needs the [policy index](prototype/README.md#policy-knowledge-base), and generated answers need Model Serving access.
- **Cases unavailable** — The basic command starts without a case database. Follow the [case desk setup](docs/product/operations.md) before starting with `--cases`.

</details>

## Architecture

```mermaid
flowchart LR
    A[Seeded Spark replay] --> B[Delta tables and Gold views]
    B --> C[Databricks SQL]
    H[Late and corrected files] --> I[Decision history]
    I --> C
    C --> D[PostingTrail]
    D --> E[Policy retrieval and Model Serving]
    D --> F[Case workflow]
    F --> G[Local PostgreSQL or hosted Lakebase]
```

The local server uses one CLI profile. The hosted app uses each user’s permissions for SQL and model calls, and the app identity for Lakebase. Deploy only the [staged package](hosted/README.md#package-and-test). Keep credentials and `prototype/.knowledge/` private.

> **About the name `reconiq`.** PostingTrail was first called Reconiq. Databricks objects such as `workspace.reconiq`, the hosted app name and the `RECONIQ_` settings keep the old name so existing deployments continue to work.

## Explore the project

| Area | Guides |
| --- | --- |
| Data engineering | [Issuer data model](docs/data-model/issuer.md) · [Spark generator](data-generator/README.md) · [90-day benchmark](platform90/README.md) · [Late and corrected files](corrections/README.md) |
| Reconciliation | [Matching and control totals](docs/product/engine-v2.md) · [Historical investigations](docs/product/history.md) · [Executive metrics](docs/product/executive.md) |
| AI and policies | [Investigation Copilot](prototype/README.md#investigation-copilot) · [Local document publishing](prototype/README.md#management-workspace) · [Evaluation](prototype/README.md#evaluation) |
| Case management | [Local setup and SLAs](docs/product/operations.md) · [Hosted case operations](hosted/README.md#cloud-case-operations) · [Access and audit](docs/product/governance.md) |
| Product and validation | [Requirements](docs/product/product-requirements.md) · [Chrome audit](docs/product/chrome-audit.md) |

## Developer checks

Run these checks with uv, Python 3.12 and Node.js 20 or later. They require no Databricks credentials. The first run downloads dependencies.

```sh
uv run --python 3.12 --with-requirements prototype/requirements.txt --with reportlab==5.1.3 \
  python -m unittest discover -s prototype
node --test hosted/quality-ui.test.cjs prototype/*.test.cjs
```

The [CI workflow](.github/workflows/checks.yml) also runs PostgreSQL integration tests and verifies the hosted package. Live workspace and browser checks are separate.

## License

[MIT](LICENSE)
