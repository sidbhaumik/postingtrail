# Reconiq connected demo

Open [Reconiq](http://127.0.0.1:8765) while the local server is running. To restart from the repository root with Python 3 and the authenticated Databricks CLI, run

```sh
uv run --python 3.12 --with mlflow==3.18.1 prototype/server.py --profile YOUR_PROFILE --warehouse YOUR_WAREHOUSE_ID --manage
```

Use the authorized workspace profile from `databricks auth profiles`. The warehouse may start on demand and consume Free Edition quota. Stop the local process with Ctrl+C.

The server binds to 127.0.0.1 only. Any local user with access to the port can read the synthetic snapshot. Use this setup only on a trusted development machine with synthetic data. Never expose it as a shared service. The CLI profile needs warehouse use and read access to the Gold view, silver_link and silver_batch in workspace.reconiq.

Opening the page or selecting Refresh data requests a combined snapshot. The server reuses a successful response for up to 30 seconds. Switching between the three historical runs uses that snapshot. The API rejects incomplete demo results. No offline transaction fallback is used. This version targets v1_n120_s42 only. For larger datasets use server-side paging and aggregation.

Case actions stay in browser local storage on this origin. Jordan Lee is a demo identity. The copilot calls Databricks Model Serving on demand. The browser gets policy text from Gold. policies.js seeds the generator and the knowledge base.

With Chrome and Playwright installed, run `node prototype/smoke.cjs` against the running server. The test uses an ephemeral browser context.

## Investigation copilot

Open a transaction and choose **Explain this result**, or ask a question about the selected purchase. Expand Source under an answer to inspect the evidence. Changing the run clears the response. Each question is independent.

The server selects a unique purchase and run from the loaded Gold snapshot, including its exact policy version and Silver batch and posting evidence. The assigned policy remains authoritative. Semantic search adds related guidance. After another tab refreshes the server snapshot, refresh the current tab if prompted. The model receives the typed question and five core evidence excerpts plus up to two supplemental sections, excluding customer and card fields. Use only synthetic questions. Databricks endpoint access and inference quota are required for databricks-gpt-oss-120b.

Responses must use known citation keys. Numeric tokens are checked against the cited excerpts. Malformed responses get one retry. Failures expose the source records instead of an unverified answer. Checks cannot establish semantic accuracy, so review claims against their citations. The model has no tools, write permissions through the application, or access to case actions. The local server uses the configured CLI identity for all requests.

Run offline checks with `python3 -m unittest discover -s prototype`. The smoke test also calls the model and expands a citation.

## Policy knowledge base

From a transaction, enter a question and choose **Search policies** to rank the entire eligible library, or **Ask** to generate an answer with the transaction's controlling policy and supporting guidance. Expand a result to inspect its text and cosine score. Scores indicate similarity only. Search returns nearest neighbors even for unrelated queries.

### Management workspace

Open [Knowledge](http://127.0.0.1:8765/#knowledge). The optional --manage switch allows local users to publish and spend inference quota. Omit it for read-only library access. This is a single trusted workstation demo without per-user authorization.

* Select Upload document and provide a supplemental ID such as TEAM-401, an effective date and a UTF-8 .md or .txt file up to 32 KiB. Use only synthetic data. Markdown requires a # title and ## sections. Plain text uses the first line as title. Review the extracted passages before publishing.
* Open a supplemental document and choose Upload new version. Version numbers increment automatically. Dates must strictly increase. Search selects the newest version effective on the chosen date. The six assigned policies are locked to preserve Gold reconciliation mappings. Other published guidance is automatically eligible for copilot retrieval.
* Ingestion shows the active job, stage and history. One writer per server. Publication embeds the combined revision in batches and verifies the Delta readback before activating it. On failure the previous revision remains active. Retry by previewing and publishing again. The demo limit is 100 passages inclusive of history.
* State in prototype/.knowledge/state.json includes normalized text, the active library and job history. Preserve this git-ignored file with the deployment. Delta retains passage and vector revisions, not this activation pointer. Raw upload files are not stored. The server caches the verified revision and scans normalized vectors locally.
* The initial nine documents come from policies.js and documents/. For a fresh environment, bootstrap the base Delta revision with python3 prototype/knowledge.py --profile YOUR_PROFILE --warehouse YOUR_WAREHOUSE_ID. The example examples/TEAM-401.md was published separately in the demo with effective date 2026-12-13.
* The publisher needs create, insert and select access for workspace.reconiq.kb_passages_v1 and invocation access to databricks-gte-large-en. No persistent search endpoint is provisioned.

### Evaluation

Select Evaluation → Run evaluation, or leave the snapshot unchanged and run

```sh
uv run --python 3.12 --with mlflow==3.18.1 prototype/evaluate.py
```

MLflow tracks locally in /private/tmp/reconiq-evaluation.db unless configured otherwise. evaluation.json contains the latest results. Six questions use transaction-scoped retrieval and generated answers, and six use full-library search. Metrics check passage rank and whether an answer cites the expected guide. They do not measure every claim's truth or production readiness. The test set is small and synthetic. Test with independently labeled issuer questions before deployment.

Known baseline errors involve deadline status. Review DATA-204 and OPS-203 when OPS-201 surfaces for overdue scenarios. Never choose a routing action based solely on cosine rank.
