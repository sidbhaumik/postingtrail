# Reconiq on Databricks Apps

This is a read-only deployment of the issuer replay, 90-day history, engine simulator, executive analytics, platform monitoring and Copilot. It requires the Databricks Apps proxy. It must never be reachable directly over a public network. Only the proxy should supply identity and access-token headers. Restrict app access to the intended workspace users.

The app requires a forwarded identity and user token on each data request. Each request builds a separate SDK client. It never substitutes the app service principal for a missing token. Users need permission to use the bound warehouse, read the referenced synthetic data and invoke the relevant model endpoints. The workspace identity screen does not prove that the user can query Gold. SQL and model authorization are enforced when accessed.

The hosted app uses the bundled policy corpus revision and history defaults. A missing or incomplete matching vector index can leave supplementary search unavailable. Cases, knowledge publishing, persistent rule edits and the local audit ledger remain local. Do not reuse the local HTTP entrypoint or provision local bearer keys in Apps.

## Package and test

From the repository root with Python 3.12, install the dependencies in hosted/requirements.txt into an isolated environment. Choose a new release directory each time.

```sh
stage="$(mktemp -d)/reconiq"
python hosted/stage.py "$stage"
python -B hosted/verify.py "$stage"
python -B -m uvicorn app:app --app-dir "$stage" --host 127.0.0.1 --port 8770 --no-access-log
```

Run `node hosted/smoke.cjs` with Playwright and Chrome in another terminal. The test simulates proxy headers on loopback. Stop the temporary server before upload. Upload only the clean staged tree.

## Workspace release

Set PROFILE, WAREHOUSE, USER_EMAIL and RELEASE for the workspace. Use a new RELEASE for each source change. For an already staged release, skip import. Check existing app ownership, resource binding and user scopes before any redeployment. Create only if absent.

```sh
python prototype/check_workspace.py --profile "$PROFILE" --warehouse "$WAREHOUSE"
src="/Users/$USER_EMAIL/reconiq/releases/$RELEASE"
databricks workspace import-dir "$stage" "$src" --profile "$PROFILE"
databricks apps create --profile "$PROFILE" --json "{
  \"name\":\"reconiq\",
  \"user_api_scopes\":[\"sql\",\"serving.serving-endpoints\"],
  \"resources\":[{\"name\":\"sql-warehouse\",\"sql_warehouse\":{\"id\":\"$WAREHOUSE\",\"permission\":\"CAN_USE\"}}]
}"
databricks apps deploy reconiq --source-code-path "/Workspace$src" --profile "$PROFILE"
databricks apps get reconiq --profile "$PROFILE"
```

After a successful deployment, sign in at the app URL and confirm the workspace identity. Check history for 108,090 groups across 90 business dates and 550 exceptions with default rules. Verify access with a second user lacking table privileges before expanding access. An uploaded folder alone does not run the application.

## Signed-in regression checks

Use the synthetic benchmark with default rules. Run these checks after a hosted release.

| Workflow | Expected result |
| --- | --- |
| Workspace access | Current workspace user and read-only access |
| History → Exceptions → Next | Groups 26–50 of 550 |
| Executive trends with Exceptions applied | 90 dates, five dates with 25 exceptions, net $9,208.41 and absolute differences $61,480.17 |
| December 12 → TXN-106800 | One $432.28 clearing, no linked posting. Cutoff and feed completeness unknown |
| December 12 → ORPHAN-106807 | One $10.14 posting with no linked clearing |
| Data health → P17 | Unverified, then 0 of 0 passed, then 1 of 1 passed for $849.99 |
| Run 3 → TXN-104830 | $129.80 cleared and $124.80 posted. Check OPS-205 and the $5.00 difference |
| Engine and Executive on Run 3 | 116 matches, 4 open, $456.55 open clearing, $437.80 eligible for review |
| Data platform | 108,090 groups, 550 open, 90 quarantined events |

Missing and unlinked history groups use a record-based summary. Questions still drive dated policy retrieval. A missing event contributes zero to aggregate controls but must never be displayed as a zero-dollar event. Review model claims against the actual transaction evidence and distinguish procedural conditions from observed facts.
