# PostingTrail synthetic issuer replay

[Domain contract](../docs/data-model/issuer.md) · [Validation query](validate.sql)

Run from the repository root with Python 3.12, uv, a configured CLI profile for the approved workspace, and serverless access.

```sh
uv run --python 3.12 --with 'databricks-connect==17.3.*' data-generator/generate.py --profile YOUR_PROFILE
```

Start with the defaults of 120 purchases and seed 42. To build a separate larger dataset add `--size 100000 --seed 42`. The larger run uses additional Free Edition quota. Supported sizes are 120 through 100000 and seeds are nonnegative signed 32-bit integers.

Each size/seed uses its own prefix in workspace.reconiq. Rerunning reuses existing Delta objects and verifies the results. It does not repair changed objects or replace them. Bump the version prefix when changing generation logic. Use the profile for the intended workspace only.

## Try the investigation in the SQL editor

```sql
SELECT run_id, as_of, purchase_ref, display_alias, merchant_name,
       amount_cents / 100.0 AS clearing_usd, candidates, evidence,
       verified, policy_id, title, body
FROM workspace.reconiq.v1_n120_s42_gold_transaction_360
WHERE purchase_ref = 'TXN-104829'
ORDER BY run_id
```

```sql
SELECT run_id, batch_id, expected_rows, received_rows,
       expected_cents, received_cents, verified
FROM workspace.reconiq.v1_n120_s42_silver_batch
ORDER BY run_id, batch_id
```

The first query should move from DATA-204 to OPS-203 to OPS-101. The second distinguishes a missing manifest from an empty batch and its correction. Timestamps are instants displayed in your SQL session timezone.

## Scope

* One fixed day and one currency. Each customer has one account and one card. The first five purchases reproduce the prototype exceptions. Remaining amounts and merchant activity use deterministic power transforms of seeded Spark hashes. The background purchases differ from the offline prototype.
* The five controlled cases stay fixed as volume increases. Scale runs test throughput, not representative exception prevalence. The six sample policies come from prototype/policies.js. No model inference, real payment records or real policies are used.
* Bronze stores source events. Silver checks expected posting counts and cents and links all visible candidates. Gold evaluates one row per run and clearing. OPS-101 denotes a match. Never sum clearing amounts across runs or candidate rows.
* Expected labels exist only in validate.sql. The assertion checks the joined view against the fixture, match totals, verified batch count and clearing cents. This is a demo control, not a production ledger or an independent source of financial truth.
