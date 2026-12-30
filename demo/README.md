# Offline demo

Run PostingTrail on your computer without Databricks.

```sh
python3 demo/server.py
```

You need Python 3.11 or later and nothing else. The server listens only on your computer and makes no network requests. Use `--port` to choose another port and `--no-open` to skip opening a browser.

## What is real and what is saved

| Part | In the demo |
| --- | --- |
| Matching, exception rules, case workflow, executive figures, timeline checks, claim validation | The application's own Python code, running now |
| Query results from Databricks SQL | Saved in `responses.json` |
| AI drafts, policy search vectors and judge votes | Saved from real model calls, for eight purchase and run pairs |
| All purchases, customers and merchants | Synthetic |

Three of the eight investigations are held, and the demo shows them as they happened. Two had incomplete or pending evidence. In the third, both judges rejected a claim.

Feedback, free-form questions and policy search are left out because they need a sign-in or live AI. Run the [full app](../README.md#quick-start) for those.

## Follow the main path

1. **Exceptions:** pick a purchase that did not match. Start with `TXN-104831`.
2. **Transaction 360°:** read the evidence and see how the decision changed over time.
3. **Investigation agent:** replay the recorded investigation, open its citations and accept the draft.
4. **Cases:** submit as Maya, the assigned analyst, then approve as the independent reviewer.

Case changes stay in memory and reset when the demo stops. The full app ties each role to a separate sign-in and stores events in PostgreSQL or Lakebase. Other pages are under **More**.

## How it works

`server.py` replaces the function that calls the Databricks API, and `cases.py` replaces the case database connection. Each request is looked up by a hash of its path and content. If the code, a prompt or a query changes, the lookup fails with an error instead of showing an answer that no longer matches.

## Update the saved data

This reads your workspace and calls its models, which can use quota. It writes only `responses.json`. The replay, 90-day benchmark, policy index and [corrections demo](../corrections/README.md) must already exist.

```sh
python3 demo/record.py --profile YOUR_PROFILE --warehouse YOUR_WAREHOUSE_ID
```

Responses that still match are kept. Add `--fresh` to replace them all.

## Browser version

[The hosted version](https://sidbhaumik.github.io/postingtrail/app/) is this same demo as static files. It loads Python for the browser ([Pyodide](https://pyodide.org)) from a public CDN, about 6 MB, then runs everything in the page. There is no server.

```sh
python3 demo/web/build.py OUTPUT_FOLDER
```

The published copy lives in the [website repository](https://github.com/sidbhaumik/sidbhaumik.github.io/tree/main/postingtrail/app). It doesn't update by itself, so rebuild and publish it after changing the demo.

## Test

```sh
cd demo && python3 -m unittest test_demo test_web
```

The tests block other network connections and subprocesses, and check the saved data for email addresses, links and tokens.
