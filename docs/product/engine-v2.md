# Reconciliation Engine 2.0

[Open Engine 2.0](http://127.0.0.1:8765/#engine) with the [local server](../../prototype/README.md) running. Choose the Databricks replay or isolated matching examples. Open a reference to inspect signed source entries. On Databricks runs, **Open Gold evidence** shows the original policy and transaction snapshot.

## Try a controlled change

1. Select Matching examples. Four of six clearing rows match, totaling $325.00. The posting-only item is visible even though it has no clearing record.
2. Expand Configure rules, disable Split postings and run the simulation. Three clearing rows now match, totaling $225.00. Source totals remain $515.00 cleared and $685.00 posted.
3. Save the applied configuration or restore defaults. The most recent ten unique configurations persist in this browser, identified by a hash of their parameters. Reapplying uses the selected snapshot. Rules never modify financial records, original policy assignments or other analysts' settings.

## Data and control boundaries

The [query](../../prototype/engine.sql) reads both Bronze feeds independently along with manifests, run times and a Gold comparison. The local Python engine filters postings by first visible run. This demo uses one issuer, one business date and USD purchase entries only. Refresh rereads the warehouse. Otherwise the server caches inputs for 60 seconds.

* Duplicate IDs within a feed, absent identity values, unsupported currency and invalid cents stop processing. Missing manifests, row or amount discrepancies block the affected posting batch. An explicit zero manifest can pass. Clearing count and cents are compared with the expected run size and Gold totals. Gold derives from the same clearing feed, so this consistency check cannot replace an independent issuer control file.
* Group by batch, account, currency and purchase reference. Each side contributes each ID once. Do not guess a link from amount alone. A matched group must balance exactly. Many-to-many groups, equal fragments, excess amounts, partial amounts and unlinked postings require investigation. A linked reversal must cancel a specific same-group posting in full and leave one replacement equal to the clearing amount.
* Each side's source count and signed cents must equal its matched plus unresolved buckets. Matched cents must agree across sides. Net difference equals clearing less signed postings. A zero difference can still contain unresolved groups. The net difference is not a loss estimate.
* The seeded Databricks replay has no linked reversal metadata or valid multi-part groups. The local examples exercise those capabilities without altering the replay. Production feeds would need a reliable shared reference and explicit reversal links.

## Default rules

| Control | Default | Effect |
|---|---|---|
| Split, combined and linked repost matching | Enabled | Disabling a rule sends affected groups to review |
| Maximum rows per side | 4 | Larger candidate groups require review |
| Cutoff grace | 0 minutes | Unposted purchases wait until the latest applicable cutoff plus grace |
| Priority value | 20,000 cents | Greater of clearing and absolute net posting value reaches P1 |
| Priority age | 120 minutes | Age since earliest clearing cutoff reaches P1 |

Source blocks always take P1. Pending items stay P3 through the waiting window. Other open groups are P2 unless a threshold is met. Within priority, older cases and larger absolute differences come first. Posting-only entries lack a clearing cutoff and use value priority only. These defaults are illustrative and require issuer validation.

## Acceptance checks

Run the offline tests in the root README. With Playwright and Chrome available, run `node prototype/engine-smoke.cjs` against the running server. This uses the live synthetic warehouse and may consume compute. Expected match counts are 115, 115 and 116 across 120 clearing rows. Run 3 matched cents are 1,505,974 on both sides.
