# PostingTrail visual and UX audit

The demo uses an analyst account and synthetic purchases. This audit covers navigation and visible layout. The two-person rehearsal still needs to exercise submission, return, resubmission and approval.

## Chrome coverage

Google Chrome 159 ran at 1440 × 900, 1024 × 768 and 390 × 844 CSS pixels. Each pass captures 26 hosted screen states including a return to the AI overview, plus five local reader states.

| Area | Screens checked |
| --- | --- |
| Issuer operations | Overview, Reconciliation, Transactions, Exceptions, Transaction 360°, Copilot, Data health |
| Investigation | Fraud intelligence, Investigation agent |
| Controls | Engine 2.0, settlement stress scenario, Cases, Workflow policies, Simulation lab, closed case TXN-104831 audit |
| Analytics | Executive, Data platform, 90-day history, Executive trends |
| Governance | Workspace access, AI quality overview, Benchmark, Calibration, Review queue, overview revisit, response performance and feedback |
| Local reader | Knowledge library, Ingestion, Semantic search, Evaluation, Access & audit |

## Findings and fixes

- On phones, the expanded sidebar pushed headings about 397 pixels down the screen. The Workspaces button now expands the menu on demand. Escape returns focus to the button. Choosing Data health closes the menu.
- At tablet width, five screens clipped metrics or controls. Responsive grids and adjusted type sizes give totals more room. Compact desktop navigation keeps governance in view.
- Narrow tables now keep the first column visible during horizontal scrolling. Minimum widths keep batch IDs legible. The batch action is keyboard accessible.
- On phones, history filters compressed into unusable inputs. Search and date fields now wrap. The audit flags any history input narrower than 150 pixels.

## Repeat the audit

Use an environment with the Databricks SDK, requests, Python Playwright and installed Google Chrome. From the repo root, run the first command with the analyst profile. For the second command, start the local reader on port 8765 using the prototype instructions.

```sh
python hosted/chrome_audit.py --profile "$DATABRICKS_CONFIG_PROFILE" --label live
python hosted/chrome_audit.py --local --label live
```

The hosted run uses SDK authentication through a request handler. It assumes the synthetic closed case remains available. Review the viewport captures in the ignored directory `prototype/.knowledge/audit/live`. Keep screenshots private. The script checks page overflow, heading position, control and metric clipping, missing input labels, sidebar visibility, browser errors and hosted HTTP failures.

These checks cover headless Chrome at simulated viewport sizes. They exclude physical-device behavior, interactive sign-in, checker-only actions, uploads, new model runs and workflow changes.
