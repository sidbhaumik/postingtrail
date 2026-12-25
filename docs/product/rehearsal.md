# PostingTrail enterprise demo rehearsal

The opening question is “Did the customer pay twice?” Use the [presenter guide](demo.md) to repeat the walkthrough. All purchases and policies here are synthetic.

## Scope and timing

This was a paced technical walkthrough. The analyst used the authenticated hosted API and the application’s fraud analysis code against the current snapshot. The checker used a separate authenticated browser session. The clock started after sign-in. The schedule below gives presenter cues. It does not measure the time required to navigate every analyst screen or deliver a spoken presentation.

| Cue | Evidence to show | Presenter takeaway |
| --- | --- | --- |
| 00:00 | Executive Run 03 matched 116 of 120 purchases. Three review items totaled $437.80. A separate $18.75 item was pending. | Review value is the amount being checked. It is not a loss estimate. |
| 02:00 | TXN-104831 had one $245 clearing record and two distinct $245 posting candidates. OPS-206 requires retaining both references. | Ask payment operations to verify which posting belongs to this purchase. Do not add the candidates together to answer the customer. |
| 05:00 | Four simulated device authorizations in 30 minutes became two in 10 minutes. Switching simulation off removed all device links. | The card history still contains two authorizations including the selected one. Sharing a device was an exercise assumption. |
| 07:00 | The Run 01 investigation took 4.30 seconds. It cited policy and posting evidence. One judge found insufficient support and the other found support. Transfer was disabled. | Show both votes. No reason for the split was returned. Do not speculate or regenerate until the model agrees. |
| 10:00 | The checker opened the closed case from the filtered queue and verified the same Run 01, P18 and seven events. The handoff and evidence check took about 36 seconds with the checker already signed in. | Read the four decision events from oldest to newest. The screen shows newest first. |
| 12:00 | Run 03 standard P18 balanced. Under Fee and ledger breaks, the statement was $14,430.78 against $14,425.78 expected. Debits exceeded credits by $2. | The simulated $30 refund uses CLR-104831. It is a scenario input and supplies no evidence of a refund to this customer. |
| 14:00 | Ask which exception type generates the most requests to the SQL team. | Offer a comparison on resolved cases with independent review for errors. |

## What changed after the return

The first submission recorded the amounts. The independent checker requested both posting references and the difference from clearing. The resubmission documented both IDs and the $245 difference. The checker approved closure of the synthetic exercise. No financial adjustment was verified. The new AI draft played no part in that earlier decision.

## Presenter notes

- If Run 01 shows a partial-data warning, point to P17 for TXN-104829. The expected count was unknown. Run 02 confirmed zero rows, then Run 03 delivered one of one. P18, the batch for TXN-104831, delivered all 118 expected rows in each snapshot.
- Use the original and focused rubric comparison only for governance questions. Both matched 94 of 108 synthetic labels. This measures agreement on the test set.
- Leave the case closed. For an external session, use a redacted slide during review. Rehearse the analyst clicks and spoken delivery separately before committing to a customer time slot.
