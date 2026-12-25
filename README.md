# Reconiq

[Customer discovery and market validation kit](docs/product/discovery/README.md)

Investigate issuer clearing and posting exceptions with synthetic data, Databricks SQL, evidence-linked explanations and versioned policy search.

**Demo release · Feature freeze** — [15-minute walkthrough, architecture and rehearsal checks](docs/product/demo.md) · [Hosted deployment](hosted/README.md)

1. Review the [issuer contract](docs/data-model/issuer.md) and [product requirements](docs/product/product-requirements.md).
2. Create the [synthetic replay](data-generator/README.md) in a development workspace.
3. Follow the [application guide](prototype/README.md) to index sample documents and run the local app.

For TXN-104829, inspect each snapshot in sequence. A missing delivery becomes a verified empty batch and then a corrected posting. Compare the evidence and policy behind each disposition.

Use synthetic data only. The local and hosted applications use a synthetic replay. It does not post financial transactions or establish customer impact.

## Development checks

Run offline tests with Python 3.12 and Node.js.

```sh
uv run --python 3.12 --with-requirements prototype/requirements.txt --with reportlab==5.1.3 python -m unittest discover -s prototype
node --check prototype/manage.js
```

The workflow on push and pull request runs isolated tests without workspace credentials. Real Databricks calls and browser checks are separate. See the [management guide](prototype/README.md#management-workspace) for draft review and publication.

## Reconciliation Engine 2.0

[Launch the rule simulator](http://127.0.0.1:8765/#engine) or [read the matching and controls guide](docs/product/engine-v2.md). The simulator uses independent Databricks clearing and posting feeds. A separate example set demonstrates split and combined transactions, reversals, duplicates and orphan postings.

## Case operations

[Start the PostgreSQL case desk](docs/product/operations.md) for balanced assignment, independent resolution review, evidence history and SLA monitoring. [Open the running queue](http://127.0.0.1:8765/#cases).

## Executive analytics

[Open the executive workspace](http://127.0.0.1:8765/#executive) to compare the three intraday Gold snapshots, inspect merchants and investigate overdue cases. [Metric definitions and briefing scope](docs/product/executive.md).

## Databricks scale benchmark

[Deploy the on-demand Lakeflow Job](platform90/README.md) to replay 108,000 purchases in Spark, isolate invalid records, verify daily financial controls and test retry behavior. [View platform metrics](http://127.0.0.1:8765/#platform) after the verification run succeeds. The historical case queue is isolated from the three-run replay.

## Historical investigations

Open [90-day history](http://127.0.0.1:8765/#history) after the benchmark completes. Use the [case desk startup instructions](docs/product/operations.md) for PostgreSQL and role access. Without `--cases`, history uses the default rules and the queue is unavailable.

- Search by reference fragment or exact numeric account or merchant ID. Databricks returns 25 groups per page. Executive trends respect the current filters. Select a date to drill into its groups. Absolute differences sum the magnitude of each group’s cleared less posted amount, independently of net variance.
- Open a reference for signed clearing and posting events. Copilot retrieves supplemental guidance as of the business date. Early dates can have no eligible policy. This dataset has no authorization, cardholder or merchant name records.
- With cases enabled, the first history request per server and rule revision imports exceptions from the fixed 108,090-group benchmark. The default queue starts with 550 cases. References begin with `S90:`. SLA clocks start at import. Absolute differences of $500 or more get P1 and the rest get P2. Use **Show history** in Cases to switch queues.
- A checker can publish new acceptance rules for splits, combined transactions and reversals with reposts. Historical decisions overlay immutable Gold results. Revisions persist in PostgreSQL. Changes to an active case’s decision return it to Open for review. Closed cases remain closed. Rule publication commits before synchronization, so reload history after an interruption to retry the import. Run one local server per database.
- With Playwright and Chrome installed, run `node prototype/archive-smoke.cjs` against the running server with default rules. It exercises live reads, a model request and the case round trip. Add `--fixture` to intercept the historical and case APIs in the test browser. The application never substitutes fixture responses when the warehouse is unavailable.

## Security and governance

[Access & audit](http://127.0.0.1:8765/#access) shows the current local roles and permissions. Start the [case desk](docs/product/operations.md) to enable PostgreSQL request logging. Checkers can review API outcomes. See [role rotation, audit boundaries and Databricks deployment checks](docs/product/governance.md).

## Databricks Apps

The [hosted release guide](hosted/README.md) covers user-authorized SQL and model access, the hosted Lakebase case desk, staging, testing and deployment. Use the allowlisted package only. Local case credentials and knowledge state must stay on the workstation.

[Open cloud cases](https://reconiq-WORKSPACE_ID.aws.databricksapps.com/#cases) to investigate replay and historical exceptions. Workspace analysts record evidence and submit decisions. A separately mapped checker returns or approves them. See the [case deployment and validation guide](hosted/README.md#cloud-case-operations).
