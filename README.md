# Reconiq

Investigate issuer clearing and posting exceptions with synthetic data, Databricks SQL, evidence-linked explanations and versioned policy search.

1. Review the [issuer contract](docs/data-model/issuer.md) and [product requirements](docs/product/product-requirements.md).
2. Create the [synthetic replay](data-generator/README.md) in a development workspace.
3. Follow the [application guide](prototype/README.md) to index sample documents and run the local app.

For TXN-104829, inspect each snapshot in sequence. A missing delivery becomes a verified empty batch and then a corrected posting. Compare the evidence and policy behind each disposition.

Use synthetic data only. This is a local development application. It does not post financial transactions or establish customer impact.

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

[Deploy the on-demand Lakeflow Job](platform90/README.md) to replay 108,000 purchases in Spark, isolate invalid records, verify daily financial controls and test retry behavior. [View platform metrics](http://127.0.0.1:8765/#platform) after the verification run succeeds. The benchmark stays separate from the operational case queue.
