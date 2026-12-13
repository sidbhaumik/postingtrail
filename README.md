# Reconiq

Investigate issuer clearing and posting exceptions with synthetic data, Databricks SQL, evidence-linked explanations and versioned policy search.

1. Review the [issuer contract](docs/data-model/issuer.md) and [product requirements](docs/product/product-requirements.md).
2. Create the [synthetic replay](data-generator/README.md) in a development workspace.
3. Follow the [application guide](prototype/README.md) to index sample documents and run the local app.

For TXN-104829, inspect each snapshot in sequence. A missing delivery becomes a verified empty batch and then a corrected posting. Compare the evidence and policy behind each disposition.

Use synthetic data only. This is a local development application. It does not post financial transactions or establish customer impact.
