# PostingTrail on Databricks Apps

PostingTrail offers cloud case management and read-only access to the issuer replay, 90-day history, engine simulator, executive analytics, platform monitoring and Copilot. It requires the Databricks Apps proxy. It must never be reachable directly over a public network. Only the proxy should supply identity and access-token headers. Restrict app access to the intended workspace users.

The app requires a forwarded identity and user token on each data request. Each request builds a separate SDK client. It never substitutes the app service principal for a missing token. Users need permission to use the bound warehouse, read the referenced synthetic data and invoke the relevant model endpoints. The workspace identity screen does not prove that the user can query Gold. SQL and model authorization are enforced when accessed.

The hosted app uses the bundled policy corpus revision and history defaults. A missing or incomplete matching vector index can leave supplementary search unavailable. Knowledge publishing, matching rule edits and the local audit ledger remain local. Do not reuse the local HTTP entrypoint or provision local bearer keys in Apps.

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
| Workspace access | Current workspace user and configured case role |
| History → Exceptions → Next | Groups 26–50 of 550 |
| Executive trends with Exceptions applied | 90 dates, five dates with 25 exceptions, net $9,208.41 and absolute differences $61,480.17 |
| December 12 → TXN-106800 | One $432.28 clearing, no linked posting. Cutoff and feed completeness unknown |
| December 12 → ORPHAN-106807 | One $10.14 posting with no linked clearing |
| Data health → P17 | Unverified, then 0 of 0 passed, then 1 of 1 passed for $849.99 |
| Run 3 → TXN-104830 | $129.80 cleared and $124.80 posted. Check OPS-205 and the $5.00 difference |
| Engine and Executive on Run 3 | 116 matches, 4 open, $456.55 open clearing, $437.80 eligible for review |
| Data platform | 108,090 groups, 550 open, 90 quarantined events |

Missing and unlinked history groups use a record-based summary. Questions still drive dated policy retrieval. A missing event contributes zero to aggregate controls but must never be displayed as a zero-dollar event. Review model claims against the actual transaction evidence and distinguish procedural conditions from observed facts.

## Lakebase activity

The first operational feature is **Workspace access → My recent activity**. When enabled, the app records the signed-in identity, request ID, time, report or investigation action, and HTTP outcome. A user sees only their own last 20 data requests. The app does not copy questions, tokens, query results, transaction IDs or policy content into this table. User identity is personal data. No automatic retention policy has been configured.

1. Attach a Lakebase Autoscaling Postgres resource with `CAN_CONNECT_AND_CREATE` to the approved branch and database. Preserve the SQL resource and delegated scopes. Use the resource’s actual database ID, which may differ from the PostgreSQL name.
2. Stage with `python hosted/stage.py --lakebase projects/reconiq-ops/branches/production/endpoints/primary "$stage"` using a fresh directory. The endpoint name is non-secret. The binding provides PGHOST, PGUSER and PGDATABASE. Do not pass a local DSN or a reusable password.
3. Run the staged verifier and deploy as above. The application service principal creates and owns `reconiq_ops.activity`. Do not initialize that schema as a developer. Database credentials are minted for each new connection. Gold and model requests still use the signed-in user's token.
4. Check the app logs for `Lakebase activity schema ready`. Open History, return to Workspace access, and verify the archive list event survives a reload. Verify isolation with separate users before broadening access.

Once enabled, an unavailable activity store blocks data reads before dispatch. A missing completion event appears as pending. The identity page remains available. The ledger covers accepted data operations only. A database owner can alter its append-only protections. Gold data stays read-only. Activity logging is separate from case history and policy publications.

For a deliberate read-only release without activity recording, omit the Lakebase argument when staging. Redeploying the previous package leaves the Lakebase database intact.

## Cloud case operations

To add the case desk, stage a new release with the existing Lakebase endpoint and role mappings. Supply verified workspace emails at deployment. Repeat each role flag for additional people. Do not commit identity lists or generated deployment folders.

```sh
stage="$(mktemp -d)/reconiq"
python hosted/stage.py --lakebase "$ENDPOINT" --analyst "$ANALYST_EMAIL" --checker "$CHECKER_EMAIL" "$stage"
python -B hosted/verify.py "$stage"
```

Grant each participant app access separately. App management permission does not confer a case role. Unmapped accounts cannot read or mutate cases. Assigned roles can see both synthetic queues including case amounts and notes through the application. Access to full Gold evidence and Copilot is still governed by that user's workspace privileges. The checker does not need direct database access. The hosted app ignores local role launchers. One account cannot have both roles. Separate people, rather than two accounts controlled by the same person, are needed for organizational independence.

- The app opens on **Exceptions**, which starts the SQL warehouse if it is stopped. **More → Workspace access** shows the signed-in role.
- **Cases** opens the issuer replay. Sync exceptions uses the selected warehouse run with default rules. A newer run refreshes open cases and invalidates outstanding reviews. Older runs and closed cases are skipped.
- **Show history** opens the separate 90-day queue. The first analyst visit per process verifies the immutable Gold benchmark before importing exceptions. The S90 prefix isolates overlapping references. Automatic assignment balances open workload within each queue. Repeated imports preserve existing events.
- **Investigation** supports reference search, filters, notes, supporting record IDs and evidence drill-through. Submit an eligible open item with a note, evidence reference and resolution code. Blocked and pending items require updated evidence. Only the assigned analyst can submit.
- **Review** lets the checker assign an open case, escalate, return a submission with a reason or approve closure. Finalized cases are read-only. A stale version requires a refresh. Reassign active cases before removing a mapped analyst.
- **Executive** combines both case queues independently of the selected replay snapshot. SLA deadlines run from opening, with P1 at 60 minutes, P2 at 240 minutes and P3 at 480 minutes. A worker escalates due cases while the app is running. On restart or queue access the desk catches up. No off-platform notifications are sent.

### One-time migration

The initial migration used `python hosted/export_replay.py "$stage"` on the reviewed synthetic-only local opening and escalation history. Never run this against real case files. The export is outside the browser asset list and must remain out of Git. The service imports original events, records a migration assignment per open case and writes a revision marker in one transaction. Original timestamps, owners, escalation flags and deadlines remain in the event history. Repeated starts skip that revision. The local database remains independent. **Omit the seed on subsequent releases.**

Run `RQ_TEST_POSTGRES=1 python -m unittest discover -s prototype` with disposable test schemas. In the live app, verify a migrated opening and the event timeline after reload. Have an analyst submit a supported decision and a checker use an independent signed-in session to inspect the evidence, return it for correction or approve closure. Avoid entering unsupported resolutions merely to test the UI.

## Workflow automation and SLA management

In Cases, checkers can expand Supervisor overview for per-owner active work, aging, absolute posting gaps and on-time closures in the selected queue. The panel pauses automatic refresh while open. Use Refresh to reload. Due soon filters active cases after their configured warning threshold. Both case roles can download the selected event history as JSON. Treat exports as sensitive because they include identities and free-text notes.

New cases use elapsed time from opening, including time in review. P1, P2 and P3 default to 60, 240 and 480 minutes. An absolute cleared versus posted difference of at least $1,000 caps the deadline at 60 minutes. This proxy for exposure does not measure confirmed loss. The shortest applicable limit wins. Specialist routing prefers an analyst with matching exception expertise at minimum active load in that queue. Urgent or high-gap cases tolerate a one-case specialist load difference. Ties follow roster order. With one analyst all assignments remain with that analyst.

To seed a new database with custom defaults, append this environment entry under env in the private staged app.yaml before deployment. Use actual roster identifiers for skills. Change revision whenever rules change.

```yaml
  - name: RECONIQ_WORKFLOW
    value: '{"revision":"pilot-2","minutes":{"1":45,"2":180,"3":480},"exceptions":{"Possible duplicate":30},"thresholdCents":50000,"highMinutes":45,"skills":{"analyst@example.test":["Possible duplicate"]}}'
```

The opening event freezes routing, revision, gap in cents, warning time and deadline. Existing records keep their original SLA. Legacy records without a warning time get a visual due-soon indicator only. The app worker records one in-app warning at the configured threshold (default 75%) and escalates overdue cases to the checker queue. If compute sleeps through both thresholds it goes directly to escalation on restart. Manual escalation suppresses automated alerts. No external notifications are sent. System events advance case versions, so refresh stale forms before retrying.

AI case brief requests a cited summary through the viewer's model access. Only the selected case's server-side status, classification, totals, references and review instructions enter the prompt. Notes and user identities are excluded. Claims undergo citation and numeric checks. Validate interpretation manually. The brief cannot change a case or authorize remediation.

## Workflow Simulation Lab

In the hosted Cases queue, select Simulation lab. An analyst can start a four-minute run. A checker can view and export it. Both roles see the latest shared run. Refresh an idle tab to pick up a run started elsewhere. Simultaneous starts return the same active run under a PostgreSQL transaction lock.

The lab uses the normal routing function, SLA evaluator and app worker. A fixed test policy gives P2 eight minutes. A $245 possible duplicate routes to a simulated specialist with a four-minute exception limit. A $1,300 amount mismatch routes to the least-loaded generalist with a four-minute high-gap limit. No real users are assigned. The append-only rq_lab_events table is separate from rq_case_events and excluded from case and executive totals. Each run has its own ID. Previous runs remain in Lakebase. Download the current JSON before starting another run if you need it in the UI.

The progress bar reflects elapsed server time. The event table shows persisted results. Polling every five seconds during a run does not generate alerts. You can leave the page and come back. To pass, each fixture needs the expected owner, three ordered events, a system warning at 180 seconds and a system escalation at 240 seconds, with no early events and at most five seconds of delay. Keep app compute running for the drill. A restart past the deadline records the breach directly and the UI flags the missed warning. No external messages or financial actions occur.

## Workflow policies

Open **Cases → Workflow policies**. This manages case-opening rules independently of document publication and reconciliation matching. On first startup the app records the current deployment settings as approved version 1 in the append-only rq_rule_events table. Later environment changes do not override approvals. Deploying a pre-administration build would bypass these rules for new cases.

An analyst edits elapsed minutes, warning percentage, absolute posting gap in USD, exception caps and specialist assignments. The shortest limit wins. At least one analyst must stay available. Availability and soft capacity apply to automatic assignment in each queue. If everyone available is full the case is still assigned with a Capacity overflow flag. A checker can still explicitly reassign an open case.

Preview impact replays historical S90 opening snapshots in timestamp and reference order, starting empty without closures. Counts describe changes in deadlines, warning times and routing, not measured productivity or predicted losses. Replay and historical labels are exact and may differ. Lab records are excluded. With no historical imports the preview has no sample. Preview never changes cases.

The analyst submits with a reason. One proposal can be pending. The checker compares it with the active version and approves or rejects with a reason. Approval takes effect immediately for future openings only. Both decisions and case imports acquire the same transaction lock. Stale versions must reload. Use Version history to restore an older approved snapshot as a new proposal with the same review process. The simulation lab continues using its fixed test policy.

## AI governance

Open Workspace access → AI governance with an analyst or checker identity. The dashboard summarizes all recorded app AI requests from the past 30 days. It includes synthetic test traffic. It excludes plain searches and record-based summaries. Request latency covers server-side retrieval and generation, excluding the surrounding activity writes. P95 is computed per workflow, configured model endpoint and system prompt hash. Calls count attempts, including retries. Rejected outputs failed the shared format, citation or numeric validator. Executive-specific formatting checks are additional and do not increment this count.

Generated answers can be rated once by the caller after a successful activity completion. Feedback categories are Helpful, Incorrect, Citation issue and Unclear. The append-only Lakebase tables ai_response and ai_rating store request identifiers, measurements and categories. The activity ledger links each ID to its caller. No raw model inputs or outputs go into these two tables. The dashboard window does not delete older records. Telemetry failures are logged and do not block the underlying answer. These counts are operational signals, not a semantic correctness score.

### Regression checks

Run from the repository root. CI scores the saved synthetic baseline in prototype/evaluation.json without cloud credentials. The live command uses the signed-in profile, hosted application, SQL warehouse and model endpoints. Run it from the same revision as the deployment so the recorded client-side prompt hash and endpoint label match the deployed code.

```sh
python prototype/regression.py
python prototype/regression.py --profile "$PROFILE" --live
```

With a profile, the runner logs aggregate metrics and configuration to the user's Reconiq AI quality MLflow experiment, verifies metric readback and exits nonzero on regression. Omitting --live with a profile logs the saved baseline. Twelve questions test first rank and top three retrieval. The first six also check whether the answer cites the expected supplementary passage. Thresholds are 10/12, 12/12 and 6/6 respectively. A citation match cannot establish that the answer correctly interprets the passage. Live runs are on demand and consume workspace capacity. No per-request text traces are exported.

### Semantic groundedness

In hosted **Copilot**, enable **Check each answer claim against its citations** before asking about a synthetic purchase. The setting is opt-in because it adds latency and two model requests per claim. Search-only, case briefs, executive summaries, history and answers without generated claims skip the check. Judges use the signed-in caller's Model Serving permissions. No endpoint is provisioned.

PostingTrail sends each claim and only the evidence referenced by that claim separately to Qwen3 Next 80B and Llama 3.3 70B. Expand the verdict beside the claim to compare votes and review the original sources. The app keeps the answer visible for human review. These checks never update a transaction, policy or case.

| Verdict | Meaning |
|---|---|
| Supported | Both judges found support for every material assertion. |
| Insufficient support | Both found a gap, such as inferring a completed refund from a refund procedure. |
| Contradicted | Both found a conflict with the supplied evidence. |
| Judges disagree | Two valid votes differ. Review the sources. |
| Check unavailable | At least one call failed or returned invalid output. |

**Workspace access → AI governance** reports the last 30 days of recorded opt-in checks, including hosted test requests. Lakebase retains verdicts, model endpoint names and the rubric hash in the response metadata. Question, claim and passage text are excluded from those metrics. Generation attempts and validation rejections count the answer model only. End-to-end request latency includes the judges.

Run the control set before the hosted regression, using a profile with app, warehouse and model access.

```sh
python prototype/regression.py --profile "$PROFILE" --controls
python prototype/regression.py --profile "$PROFILE" --live --semantic --spacing 20
```

The controls contain two examples per substantive class. They check the exact rubric on known examples, not general accuracy. The hosted regression reuses the existing 12 retrieval questions. Only the first six generate answers. Numeric per-question metrics follow fixture order starting at 1. MLflow receives no raw claims or passages from this runner. It records the model names, rubric hash, corpus revision for live runs, verdict counts, coverage, agreement and the strict pass gate.

- Coverage is the share of generated claims with two valid votes. An answer without claims cannot pass.
- Groundedness is the share of evaluated claims supported by both judges. The potential hallucination rate counts only matching unsupported or contradicted votes. Disagreements remain in the denominator of both rates. The rates are omitted when nothing could be evaluated.
- The live semantic gate requires the existing retrieval and citation thresholds and six fully supported answers. Missing answers, disagreements and unavailable checks fail the gate. Review those categories separately before concluding that quality declined.
- The judges measure support in selected evidence. They can share biases, miss errors or agree on incorrect source material. They do not assess completeness or policy applicability beyond the evidence provided.

### AI Quality & Governance

Open #quality with an analyst or checker identity. The Overview compares observed model and prompt versions by UTC day over the last 30 days. Rates exclude unavailable votes and include disagreements in the denominator. Treat differences as descriptive because traffic varies. Response performance links to feedback and latency.

In Benchmark an analyst selects a synthetic claim and runs two judges. The versioned bank contains 36 evidence scenarios with three candidate claims each across authorization, clearing, posting, fraud, disputes and controls. The candidate label stays out of the judge prompt. These are internally authored test expectations awaiting independent validation. The bank measures judge classification, not Copilot generation quality.

In Review queue a separate checker can record a verdict and rationale. A mismatch with the expected label or a checker correction opens a finding. Record remediation evidence to resolve it. Resolution is a human attestation. Rerun the claim separately to verify a fix. Reviews never overwrite original votes, dataset labels or MLflow scores. Keep notes free of customer data. Audit JSON contains workspace identities, notes, synthetic examples and daily aggregates. Handle it as internal data. Trial history currently loads in full.

With the project Python environment activated, run a small hosted sample with
`python prototype/risk_gate.py --profile "$PROFILE" --limit 3`.
This adds real synthetic trials to the review queue and logs their IDs, rubric, dataset version and scores to the caller's Reconiq AI quality experiment. UI-only trials persist in Lakebase. A sample can exit successfully but has gate_passed=0.

Before promoting a hosted AI candidate run
`sh prototype/release_check.sh "$PROFILE"`.
This first requires the existing live retrieval and generation gate, then runs all 108 labeled claims (216 judge calls, at least 35 minutes with default spacing). The new benchmark gate requires every vote pair to agree with its expected label. Missing or disputed judgments block promotion. The command tests the currently hosted build, so verify which version is deployed first. This is an operator-invoked check. GitHub CI runs offline tests without Databricks credentials.

### Judge calibration

Open AI Quality & Governance → Calibration. Choose Rewritten rubric or Focused revision. The baseline is the original 108-claim synthetic run, with the same two judge models in the same order. Each comparison uses a frozen replay of claims and cited evidence. The generator, operational rubric, review history and release thresholds stay unchanged.

- Improved means only the candidate matches the reference. Regressed means only the baseline matches.
- Unresolved means neither matches, even if the error changed. Stable means both match.
- Consensus accuracy counts all 108 claims. A disputed or unavailable pair fails its example. False support counts unanimous support for a reference labeled unsupported or contradicted.
- Analysts can retest individual claims. Each click sends two model requests via the signed-in user and appends a separate Lakebase record. The audit export includes the latest 100 retests per configuration. Repeats can reveal instability. They never replace the benchmark or resolve an issue.
- The release indicator covers the judge benchmark only. Any failed example blocks it. No automatic promotion occurs. Check the separate hosted generation gate and use independent, expert-labeled examples before changing production. This replay uses known examples for prompt development and does not estimate performance on unseen cases. Results can vary across calls or model endpoint revisions.

To reproduce a comparison from the repository root, use an activated Python environment with the workspace SDK. Set PROFILE to the analyst profile, AUDIT to the private JSON export containing every baseline trial, BASELINE to its complete MLflow run ID and REPLAY to a fresh private JSONL path.

```sh
python prototype/calibration.py --profile "$PROFILE" --output "$REPLAY" --focused
python prototype/compare_judges.py --profile "$PROFILE" --audit "$AUDIT" --baseline "$BASELINE" --replay "$REPLAY" --output prototype/focused.json
```

For the rewritten rubric omit --focused and specify prototype/calibration.json as the comparison output. Each full replay makes 216 model calls. The comparison verifies the baseline trial IDs, examples, rubric, model order, per-claim MLflow match metrics and vote consistency. It logs the comparison to the caller's Reconiq AI quality experiment. A blocked candidate writes the report and exits nonzero. A validation error prevents publication. Review the generated vote-only files, run tests and stage a new release to update the hosted comparisons. Keep the audit export and raw replay outside Git.

### Settlement intelligence demo

Open Engine 2.0 → Run 03 → Settlement intelligence. The existing SQL replay supplies clearing, posting, cutoff and manifest data. Both scenarios use fixed USD test statements and journal entries for the synthetic P17/P18 batches. They are illustrative and read-only. A separate simulated duplicate reference is flagged for investigation without automatically adjusting settlement. No bank files are uploaded or accounting entries written.

The balanced scenario isolates posting differences from settlement. Select Fee and ledger breaks for linked credits and an adjustment, a $5 statement variance and $2 debit excess in P18. Inspect posting groups opens the same batch in the existing queue. Use Run 01 to see the source block, Run 02 for the delayed posting and Run 03 for recovery.

Amounts are integer cents. The example issuer earns 150 basis points on adjusted batch principal rounded half up and pays 20 cents per clearing. Settlement age uses the replay clock and a simulated 15:00 UTC deadline. Posting exposure sums absolute differences for actionable groups, excluding pending and blocked groups. Zero-net duplicate risks can still require review. Control variances overlap and must not be summed as realized losses. The sampled scenarios are tied to the original synthetic source IDs. Independent network/GL ingestion and actual fee contracts remain outside this demo.

### Fraud intelligence demo

Open #fraud or choose **More → Fraud intelligence** in the sidebar. Shared device demo focuses on TXN-104831. The browser uses the same authenticated Gold snapshot as Transaction 360°, scoped to a single run. Select a graph node to inspect the associated purchases. Pivot to another purchase or open its 360° evidence. Search accepts a purchase reference, customer alias, numeric customer, merchant, account or card ID, card ending or merchant name.

The selected purchase and earlier authorization timestamps in this 120-purchase replay define the available history. Customer, account, card and merchant links use exact issuer IDs. Shared names and card suffixes are search aids only. The replay has no device telemetry. A switchable exercise assigns SIM-07 to TXN-104900, TXN-104918, TXN-104917 and TXN-104831. At the last transaction, four customers share the simulated device within 30 minutes. Change to 10 minutes to see two events in the window. Disable device simulation to remove the device evidence and related indicators.

The rules flag two or more customers per device across the available history. Velocity thresholds count the current authorization and the inclusive preceding window, with three purchases per device, two per card or five per merchant. These are illustrative investigation prompts without calibrated fraud probabilities or automated customer actions. The view does not merge identities, ingest live device events or search the 90-day archive.

### Investigation agent demo

Open #agent in hosted PostingTrail as an analyst or checker, or select Run investigation agent from Transaction 360°. Select TXN-104831 on Run 01, optionally include simulated device evidence and run the investigation. Use TXN-104829 on Run 01 to demonstrate an incomplete feed. The run button uses the signed-in account's SQL and model permissions.

The server selects the transaction from the revision-checked 120-purchase Gold replay and compares independent Engine 2.0 clearing and posting records. The Gold snapshot sorts posting IDs and amounts separately, so both sets are checked independently. Issuer links are exact ID matches through authorization time. The optional device exercise stays out of model evidence. No live device feed, customer harm determination or fraud decision is involved.

The planner selects one of three fixed supplemental policy searches. Invalid planner output uses a fixed fallback. The assigned policy remains authoritative if semantic retrieval fails. Pending, blocked and inconsistent evidence holds the draft. Otherwise up to three generated claims undergo numeric and citation checks, then two semantic votes per claim. All claims must receive two supported votes, and the draft must cite both the assigned policy and transaction evidence, to enable analyst handoff. Review the actual claims even when both judges agree.

Export evidence JSON to retain the current report and votes. The browser keeps only the latest draft in memory. Lakebase stores activity and quality measurements. For an eligible report, acknowledge review and open Cases. An owner can explicitly copy the draft into blank fields on the same open case and replay run. Existing notes are preserved. No case creation, resolution selection, submission, checker approval or financial adjustment is automated. Case actions retain the existing server-side controls.
