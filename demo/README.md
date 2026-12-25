# Offline demo

Run Reconiq on your computer without Databricks.

```sh
python3 demo/server.py
```

You need Python 3.11 or later and nothing else. The server listens only on your computer and makes no network requests. Use `--port` to choose another port and `--no-open` to skip opening a browser.

## What is real and what is saved

| Part | In the demo |
| --- | --- |
| Matching, exception rules, executive figures, timeline checks, claim validation | The application's own Python code, running now |
| Query results from Databricks SQL | Saved in `responses.json` |
| AI drafts, policy search vectors and judge votes | Saved from real model calls, for eight purchase and run pairs |
| All purchases, customers and merchants | Synthetic |

Three of the eight investigations are held, and the demo shows them as they happened. Two had incomplete or pending evidence. In the third, both judges rejected a claim.

Cases, feedback, free-form questions and policy search are left out because they need a database, a sign-in or live AI. Run the [full app](../README.md#quick-start) for those.

## How it works

`server.py` replaces only the function that calls the Databricks API. Each request is looked up by a hash of its path and content. If the code, a prompt or a query changes, the lookup fails with an error instead of showing an answer that no longer matches.

## Update the saved data

This reads your workspace and calls its models, which can use quota. It writes only `responses.json`. The replay, 90-day benchmark, policy index and [corrections demo](../corrections/README.md) must already exist.

```sh
python3 demo/record.py --profile YOUR_PROFILE --warehouse YOUR_WAREHOUSE_ID
```

Responses that still match are kept. Add `--fresh` to replace them all.

## Test

```sh
cd demo && python3 -m unittest test_demo
```

The tests block other network connections and subprocesses, and check the saved data for email addresses, links and tokens.
