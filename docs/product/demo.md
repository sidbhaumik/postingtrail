# Reconiq customer demo

**Did the customer pay twice?** An issuer investigator needs to explain why one purchase has two possible posting records. Follow the evidence through the case decision. Reconiq brings the transaction, network of related purchases, policy and review history together. The demo uses synthetic records throughout.

## Rehearsal

Allow ten minutes before screen sharing. Sign into the hosted app as the analyst. Check that the app, Starter Warehouse and Lakebase are available. Keep the case closed. This walkthrough needs no sync, reset, approval, assignment or customer action.

Run the preflight from the repository root with the Databricks SDK and requests installed. Use an existing analyst profile. A separate checker profile can independently verify governance and the closed case without running SQL.

```sh
python hosted/preflight.py --profile "$ANALYST_PROFILE" --role analyst
python hosted/preflight.py --profile "$CHECKER_PROFILE" --role checker
```

The checks use the hosted app and log activity. An empty demo queue can trigger the app's existing initial import on analyst access. Do not run against an uninitialized environment expecting a read-only check. If the checker uses browser sign-in only, open Cases in a separate session and confirm the checker role and the same history manually.

Open the sections below in separate tabs. Rehearse the agent once. Keep that result open for a slow network or model response. Predictions may vary. Share the application window only. Hide account addresses, internal notes, deployment URLs and unrelated browser tabs. Case history displays actor identities. Use the slides for the review segment with external audiences unless the identifiers are cleared for display.

## 15-minute walkthrough

| Time | Presenter action | Evidence and narrative |
|---|---|---|
| 0–2 min | Show the opening question. In [Executive](https://reconiq-WORKSPACE_ID.aws.databricksapps.com/#executive) choose Run 03 and open the review items. | One purchase at Summit Outfitters cleared for $245. Ask how the audience would verify the posting today. |
| 2–5 min | Open TXN-104831 in Transaction 360°. Expand both posting references and the assigned procedure. | Two $245 candidates require verification under OPS-206. Neither the second charge nor a customer loss has been established. |
| 5–7 min | In [Fraud intelligence](https://reconiq-WORKSPACE_ID.aws.databricksapps.com/#fraud) choose Shared device demo. Change 30 minutes to 10, then disable simulation. | Four authorizations become two inside the window. The device links are simulated. Exact issuer relationships remain. |
| 7–10 min | Open [Investigation agent](https://reconiq-WORKSPACE_ID.aws.databricksapps.com/#agent) on TXN-104831, Run 01. Use the first objective and run once. Open citations and both judgments. | The assigned procedure governs. If a claim is held, explain why transfer is disabled. Show the source records regardless of the model outcome. |
| 10–12 min | In [Cases](https://reconiq-WORKSPACE_ID.aws.databricksapps.com/#cases) select Closed, search TXN-104831 and open the history. | Read from oldest to newest. The analyst submitted, the checker returned, the analyst resubmitted, and the checker approved. This is a previously completed case. Today's draft did not cause those events. |
| 12–14 min | In [Engine 2.0](https://reconiq-WORKSPACE_ID.aws.databricksapps.com/#engine) choose Run 03 and Settlement intelligence. Switch to Fee and ledger breaks. | The simulated statement differs by $5 and GL debits exceed credits by $2. The $30 refund linked to CLR-104831 is simulated. No customer refund was verified. |
| 14–15 min | Close with the pilot question. | Which exception type requires the most SQL support? Agree on a sample of resolved cases and baseline measures before discussing savings. |

## Recovery and repeatability

- If SQL is slow, use the prepared tab and show the case history. If access is denied, verify the account and return to Workspace access. Avoid repeated model calls.
- If the agent is unavailable, use TXN-104829 on Run 01 to explain an incomplete feed. Run 02 shows a verified empty delivery. Run 03 shows the corrected posting. If the entire app is unavailable, present the five slides and identify this as an offline walkthrough.
- For AI governance questions show the [Calibration tab](https://reconiq-WORKSPACE_ID.aws.databricksapps.com/#quality). The original and focused rubrics both matched 94 of 108 synthetic labels. Neither passed the strict gate. This measures the judges, not fraud detection accuracy.
- After rehearsal, close tabs with identities or evidence exports. Start each new walkthrough by reloading the demo links. Reuse the historical case without clearing any data.

## Architecture

```mermaid
flowchart LR
  A[Analyst or checker] --> B[Reconiq on Databricks Apps]
  B -->|User permissions| C[Databricks SQL]
  C --> D[Gold transaction replay and policy index]
  C --> E[Clearing, posting and delivery controls]
  B --> F[Read-only investigation agent]
  F --> C
  F --> G[Model Serving and paired judges]
  B -->|App identity| H[Lakebase cases and review audit]
  I[Offline calibration runner] --> G
  I --> J[MLflow evaluation runs]
  I -->|Versioned comparison files| B
```

## Pilot scorecard

Use the same mix of resolved exceptions for both workflows. Record median minutes from assignment to complete evidence, analyst SQL support requests per case, and returns for missing information per submission. Have an independent reviewer check incorrect conclusions and omissions. Report sample size and counts alongside rates. Quantify savings only after measuring the baseline and reviewing error rates.

The feature freeze covers this demo path. Restrict changes to defects, accessibility, reliability, security and rehearsal findings. Record audience feedback separately before prioritizing product work.

See the [Chrome audit](chrome-audit.md) for workspace coverage and rerun instructions.

## Two-account handoff

At minute 10, pause on the evidence and say “We have two possible postings for one purchase. What would you need to see before telling the customer they paid twice?”

- **Analyst** — Show OPS-206 and both $245 candidates. If the agent holds the draft, show the cited evidence and review status. Leave the draft in place. Explain that a human still needs to verify the ledger.
- **Checker** — In the separate session, confirm Case checker in Workspace access. Open Cases, filter to Closed and select TXN-104831. Confirm Run 01 and read the final four actions aloud. Submit, Return, Submit, Approve. Explain what changed after the return without sharing private notes.
- **Analyst** — Return to Run 03 for settlement. Explain that the $5 cash difference and $2 ledger imbalance belong to the batch. Neither determines whether this customer paid twice.

If the checker session expires, use the historical audit for continuity and record the independent check as pending. Keep the timer running through the switch.

### Technical rehearsal record

See the [two-account rehearsal results](rehearsal.md). Preflight now checks the executive review item, two distinct posting references, batch delivery changes and the closed Run 01 decision history. Reserve the checker session before starting the timer. For external audiences, use a redacted history view or slides because the app displays names and notes.
