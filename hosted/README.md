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
