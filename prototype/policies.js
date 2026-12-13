// Synthetic operating procedures for the Meridian Bank demo only.
const policies = [
  ['OPS-101', 'Verify and close', 'Check the purchase reference, account, currency and amount against a single posting. Record the matching evidence and review outstanding case notes before confirming closure.'],
  ['DATA-204', 'Overdue posting feed', 'Check the delivery manifest and cutoff. When a required batch is overdue, route the batch ID and affected run to data engineering. Defer the financial conclusion until delivery controls pass.'],
  ['OPS-203', 'Missing posting after cutoff', 'Confirm the processing window has closed and delivery controls passed. Send the clearing reference and run ID to payment operations for processor verification. Leave account impact unconfirmed.'],
  ['OPS-205', 'Amount discrepancy', 'Compare clearing and posting amounts in the same currency. Document both references and the difference for payment operations. Leave adjustments for authorized review.'],
  ['OPS-206', 'Multiple posting candidates', 'Retain all candidate references. Ask payment operations to verify the linkage before selecting a posting. A repeated amount alone cannot establish a duplicate charge.'],
  ['OPS-201', 'Open processing window', 'Record the applicable cutoff and recheck after that time. Verify batch completeness before escalating a missing posting.']
]
