# Reconiq | Issuer reconciliation MVP

Draft 0.1 · 12 December 2026 · [Market evidence and discovery gate](market-research.md)

## Product outcome

A card operations analyst can investigate an unmatched clearing item, cite the records checked and route the case without writing SQL or requesting a custom extract. The longer-term product combines reconciliation and transaction investigation. Start with a single issuer's daily purchase reconciliation inside its Databricks workspace.

**Proposed boundaries.** Use synthetic USD purchases, one processor, one clearing format, daily batch delivery and an issuer-defined posting deadline. Exclude live account data, autonomous financial actions, fraud decisions, network settlement accounting, FX and automated resolution of split transactions. Route unsupported events to review and retain their value in controls.

## Five-minute demonstration

Open the daily queue. Select an $849.99 purchase with no posting. The merchant and authorization are linked. The expected posting batch is missing, so the analyst routes the issue to data engineering. Replay a complete file after the deadline. If the posting is still absent, the analyst sees a payment operations candidate. In a third run, a late posting arrives. Show the match, prior decisions and current case status side by side. A human confirms closure.

Success means the reviewer can explain why the recommendation changed at each step using dated evidence, even with the model disabled.

## Functional requirements and acceptance tests

| ID | Requirement | Pass condition |
|---|---|---|
| R1 | Register each delivery with business date, source, batch ID, checksum, expected count and amount, ingestion time and version. | Replaying identical input preserves counts. Changed contents under the same ID require a recorded correction. |
| R2 | Validate schema, keys, currency, signed integer cents and source totals. | A failed control blocks financial conclusions for the affected scope. Invalid rows remain inspectable. |
| R3 | Join clearing to postings using issuer, account token, stable purchase reference and transaction type. Compare currency and amount separately. | A single eligible pair agrees exactly. Repeated keys remain ambiguous. Never reuse a posting. Amount and date alone cannot establish identity. |
| R4 | Correlate authorization and effective-dated merchant attributes as supporting evidence. | Missing context carries a visible warning. An authorization alone cannot establish a posting. |
| R5 | Show a queue with business date, reason, age, amount, owner, status and feed state. | Filters reproduce the same records for a pinned run. Pending and blocked amounts are excluded from confirmed match totals and labeled separately. |
| R6 | Show Transaction 360 with event time, ingestion time, source IDs, rule version and evidence links. | Analyst can reconstruct any retained run and identify which feeds were checked, including searches returning zero results. |
| R7 | Draft an investigation note from authorized evidence. | Every factual statement links to evidence. Missing or contradictory evidence is explicit. Unsupported output falls back to a structured template. |
| R8 | Assign, comment, escalate and resolve with a reason. | Only authorized humans update cases. Each change records actor, timestamp, prior state and run. Concurrent stale updates are rejected. |
| R9 | Replay corrected inputs. | A new run supersedes the previous result without erasing the prior evidence or silently closing cases. |

## Routing rules

Apply in order. Configure deadlines using an issuer calendar, time zone and business date. Never infer completeness from the newest row alone. For the simulator use an independently generated delivery manifest. An issuer must confirm a trustworthy equivalent before a pilot.

| Condition | Result | Next action |
|---|---|---|
| Required input invalid, overdue or missing a trusted completeness signal | Data blocked | Route one grouped issue to data engineering |
| Expected input still within delivery window and absent | Awaiting feed | Recheck after scheduled delivery |
| Unsupported event or ambiguous business key | Review | Inspect linked candidates |
| Unique eligible posting with equal amount and currency | Matched | Retain evidence |
| Unique pair with conflicting financial values | Discrepancy | Show both amounts for review |
| No posting and deadline still open | Pending | Recheck at cutoff |
| No posting after deadline and all controls pass | Missing posting candidate | Escalate for processor verification |

Track unmatched postings in a separate reverse-control list. A missing warehouse row cannot establish that a customer account was harmed. Never aggregate both sides as financial loss.

For each run, reconcile source counts and signed cents by currency and side across mutually exclusive result buckets. Retain rejected rows separately. If a malformed amount prevents summation, mark totals unverifiable and block the affected scope.

## Implementation outline

| Component | Responsibility |
|---|---|
| Synthetic generator | Seeded event histories, independent manifests and hidden expected outcomes isolated from the app and model |
| Delta and Lakeflow | Versioned raw deliveries, standardized events, quality results, links, run snapshots and exception evidence |
| Databricks SQL and Unity Catalog | Governed views for queue and drill-through with scoped user access |
| Databricks Apps | Customer-workspace UI for evidence review, case assignment and disposition |
| PostgreSQL or Lakebase | Transactional case state, optimistic concurrency and append-only case history |
| Approved model endpoint and MLflow | Evidence-bound drafts, evaluation and redacted traces |

Use [Lakeflow expectations](https://docs.databricks.com/aws/en/ldp/expectations) alongside explicit batch controls. Use [Databricks Apps user authorization](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth) for restricted reads. Verify cloud, region, feature availability, model routing and egress before deployment. No cloud has been selected. A workspace deployment alone cannot guarantee data residency.

Restrict ingestion writes to pipeline identities. Enforce case permissions server-side and recheck access when opening evidence or cached summaries. Restrict model inputs to allowed fields. Treat merchant text as untrusted data. Disable unrestricted SQL and all model write tools. Test access denial across portfolios, links, notes and traces. Use synthetic tokens only.

## Validation plan

Start with hand-checkable fixtures for exact match, same-amount unrelated purchase, missing batch, bad totals, early arrival, overdue absence, duplicate key, amount mismatch, unsupported currency, split clearing, absent authorization, unmatched posting, replay and correction. Include deadline equality and weekend cases. Reserve independent seeds for evaluation.

| Proposed release gate | Measurement |
|---|---|
| No incorrect automatic matches in the curated suite | Report correct automatic pairs / all automatic pairs and coverage of eligible true pairs separately. A zero-match run fails. |
| No false missing-posting escalations on blocked or pending fixtures | Compare routing to hidden expected outcomes by reason |
| All control tests pass | Verify counts, cents, replay and supersession on both sides |
| All displayed AI findings supported | Human review of claim accuracy and source entailment, including abstentions. Record fallback rate separately. |
| No unauthorized reads or case changes in the test suite | Exercise analyst, supervisor and restricted identities |
| Faster investigation at equal or better routing accuracy | Target 30% lower median active time than the strongest baseline. Measure handoffs and waiting separately. |

Run a pilot with three analysts and 12 comparable cases each. Rotate case variants across saved SQL, [Genie with trusted assets](https://docs.databricks.com/aws/en/genie-agents/concepts) plus existing ticketing, and Reconiq. Give every arm the same source access, business rules and training. Score the route and evidence blind. Repeat a subset with template-only summaries to isolate AI value. This small study informs iteration and cannot establish population-wide gains.

## Delivery sequence

1. **Week 1** — Validate the workflow, agree on source contracts and prototype the three-run demo.
2. **Week 2** — Build the simulator, manifests, ingestion and replay tests.
3. **Week 3** — Implement reconciliation, completeness gates and governed evidence views.
4. **Week 4** — Deliver the queue, Transaction 360 and case history.
5. **Week 5** — Add evidence-bound summaries, the Genie baseline and access tests.
6. **Week 6** — Run evaluation, measure compute costs and conduct a synthetic demonstration.

Expand toward one million clearing rows after fixture correctness. Defer free-form investigation, predictive matching and new networks until pilot results justify them.

## Decisions required from a design partner

Confirm the shared reference key, posting calendar, completeness signal, corrected-file convention, system of record for cases and person authorized to close them. If the issuer already owns matching, accept a supplied exception ID and source references as the starting point.
