# Larkspur Pantry

Product `larkspur-pantry` version `1.0.0` built by Forge from `mold/v1.0.0.json`.

Issue: #2

## Layout

- `product.json` — product manifest
- `mold/v1.0.0.json` — discovered mold committed with this release
- `app/decision.py` — executable decision module generated from the mold
- `app/server.py` — shared runtime launcher
- `issues/issue-2.md` — order issue record

## Launch

Install the harness runtime on `PYTHONPATH`, then start the product from this checkout:

```bash
PYTHONPATH=<checkout>:<harness-src> python -m app.server
```

The deployment manager sets the required environment variables:
`HARNESS_PRODUCT_ID`, `HARNESS_VERSION`, `HARNESS_RUN_ID`, `HARNESS_ORDER_ID`, `HARNESS_PRODUCT_HOST`, `HARNESS_PRODUCT_PORT`, `HARNESS_DB_PATH`, `HARNESS_WORKDIR`, `HARNESS_RELEASE_CHECKOUT`, `HARNESS_RELEASE_COMMIT`, and `HARNESS_DECISION_MODULE`.
