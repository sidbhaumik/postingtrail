# Case operations

[Open the queue](http://127.0.0.1:8765/#cases). Use only synthetic records and notes. PostgreSQL holds operational events, while Databricks remains the read-only source of reconciliation evidence.

## Local startup

Run these commands from the repository root with Docker, uv and an authenticated Databricks CLI profile. Start Docker Desktop first.

```sh
python3 prototype/setup_cases.py
docker compose up -d --wait cases
uv run --python 3.12 --with-requirements prototype/requirements.txt prototype/server.py --profile YOUR_PROFILE --warehouse YOUR_WAREHOUSE_ID --manage --cases
```

The PostgreSQL 16 service listens on 127.0.0.1:55432. The named cases volume survives a restart. Stop it with `docker compose stop cases`. Keep the generated postgres.key file with the volume. The service can instead use RECONIQ_CASE_DSN for a dedicated development database. The app initializes its event table and guard trigger on startup. Omitting --cases disables the desk.

## Guided replay

1. Open prototype/.knowledge/jordan.html and follow the local link. Select Run 01 and Sync exceptions. Five default-rule groups enter the queue on first sync. Each goes to the analyst with the fewest active cases. Ties go to Jordan. Selecting Mine filters to your own assignments. Use maya.html for the other analyst.
2. Inspect TXN-104829. The missing delivery prevents submission. Record a synthetic note, then sync Run 02 and Run 03 in sequence. Sync affects the entire active queue. Repeated and older snapshots are ignored. A new snapshot invalidates any pending review and preserves its history.
3. A match never automatically closes a case. As the owner, select Posting verified, enter a note and a supporting reference from the posting evidence, then submit. References are free text and require human verification. No files or funds move.
4. Open checker.html in a separate browser context. Filter to Review, inspect the evidence, explain the decision and approve or return. The checker may also reassign open cases. Closed cases are read-only. A later issue on a closed reference needs separate investigation outside this demo.

## Controls and scope

* Cases are keyed by the unique purchase reference of this single issuer and replay. Local Engine 2.0 rule simulations are excluded. Transaction 360 and the engine link to this shared queue.
* SLA starts when a case opens. P1 allows 60 minutes, P2 240 and P3 480. The original deadline stays fixed. A server worker checks every 30 seconds while running. Missed deadlines are flagged on the next check or queue access. Manual escalation is also available. Escalation is internal to the checker queue, without outbound alerts.
* Each action appends a timestamped event with actor, state and source IDs. A PostgreSQL advisory transaction lock serializes writes. A stale version is rejected. The trigger rejects updates, deletes and truncation. Database administrators retain control of the database. This is not independently tamper-proof storage.
* The dashboard shows active workload, review backlog, overdue cases, closed cases and on-time closures. All local readers can inspect the synthetic queue. Role launchers contain bearer credentials, stay out of Git and must be kept private. Roles demonstrate separation of duties but do not verify independent human identities. Replace them with authenticated user identities and least-privilege database grants before real use.
* Earlier per-browser notes are left untouched and excluded from the shared event history. Knowledge approvals have their own roles.

## Tests

Run the standard Python suite with RQ_TEST_POSTGRES=1 and a dedicated test database. Each integration test creates and removes only its own random schema. GitHub Actions uses an ephemeral PostgreSQL service. With Playwright and Chrome installed, run `node prototype/cases-smoke.cjs` against the local service after the initial sync.
