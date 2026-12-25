# PostingTrail access and audit

Run the [local case desk](operations.md) with both role systems enabled. Open **Access & audit** to inspect the current tab’s effective permissions. The server resolves the two credentials independently. A missing or unknown credential gets reader privileges in that workspace. Local readers can view synthetic data and invoke read APIs. The local server ignores forwarded identity headers.

Use the role launchers in the private, Git-ignored directory `prototype/.knowledge`. **Clear session roles** removes both credentials from the current tab. To revoke an existing credential across tabs, stop PostingTrail, run the command below and restart. Replace checker with jordan, maya, author or reviewer as needed.

```sh
.venv/bin/python prototype/setup_cases.py --rotate checker
```

The launcher is replaced along with the key. No database password changes. Local keys are bearer credentials shared by role, so audit records identify a role or demo persona without proving a human identity. Never upload launchers, role keys, database credentials or local knowledge state.

## Audit coverage

With `--cases`, accepted API routes for data and workflow requests record a start before dispatch. If the insert fails, the server returns HTTP 503 before dispatch. Completion records contain the HTTP status. A pending entry can mean a request is running, a process stopped or completion logging failed. For asynchronous work inspect the underlying job history. Audit and business writes use separate transactions.

The ledger excludes request bodies, reference IDs, query strings and raw headers. It omits static files, identity checks and requests rejected before routing or JSON parsing. The checker’s own audit lookup is logged. Use the case timeline for transaction-specific workflow evidence. Database triggers reject ordinary updates, deletes and truncation. A database owner can change those protections. No automated retention or external archival is configured.

## Databricks preflight

```sh
.venv/bin/python prototype/check_workspace.py --profile YOUR_PROFILE --warehouse YOUR_WAREHOUSE_ID
```

This checks identity, Apps inventory, warehouse state and benchmark coverage. It skips SQL if the warehouse is stopped. A successful check does not establish deployment rights or service-principal permissions.

Keep the current HTTP server on loopback. Before a hosted rollout, replace local role launchers with verified workspace identity and group grants, bind warehouse and model resources, move mutable files and workflow records to durable managed storage, and verify access using distinct workspace users. Do not expose the local server through a public tunnel.

For the local Chrome check run `node prototype/governance-smoke.cjs` with Playwright installed and the case desk running.
