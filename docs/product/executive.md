# Executive analytics

Open [Executive](http://127.0.0.1:8765/#executive) after starting the [case service](operations.md). The page opens at run 03. Refresh to update the live queue. Gold reads can reuse a 30-second server cache.

## Two reporting clocks

The Databricks replay covers one synthetic business day. Each run re-evaluates the same purchases. Do not sum runs. Click a bar to select an as-of time and a merchant or category to inspect the exceptions. Select a transaction to open its evidence in the corresponding run.

* Match rate divides matched purchases by all purchases in that run, including pending and blocked records.
* Review value sums clearing amounts for missing postings, ambiguous links and amount discrepancies, once per purchase. The full value of a mismatch is included, not just its variance. The amount is neither a loss estimate nor a forecast.
* Open items include all unmatched purchases. Merchant rates divide open purchases by that merchant's total purchases. Only merchants with open items appear. Reason categories describe observed conditions. They do not establish merchant fault or confirmed root cause.
* The PostgreSQL queue reflects current case state, even when viewing an earlier run. It can lag the selected snapshot until an analyst syncs evidence and a checker approves closure. The dashboard never syncs or closes cases. Active age starts at case creation. Overdue cases are active at or after the due time. On-time closures include cases closed at the deadline. An empty denominator displays a dash.
* Submissions count all attempts by the submitting analyst. Active and closed counts use the current or final owner. Resolution reasons come from approved cases. These are operational volumes, not performance ratings.

## Briefing

Generate the daily brief on demand. The service refreshes the report and sends aggregate facts, including the leading merchant name, to the configured Databricks chat endpoint. Earlier selections exclude future runs from the prompt. Individual case notes, employee identities and transaction references are omitted. Expand sources to check each claim. Citation and number checks cannot verify all wording. If generation or validation fails, the UI displays calculated facts. No automatic delivery or recurring job is configured.

Run `node prototype/executive-smoke.cjs` with Playwright and Chrome against the seeded demo. The check invokes the warehouse and model, and expects the Run 01 cases.
