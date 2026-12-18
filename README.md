# Smart IT Service Desk

An explainable academic IT support automation prototype built with a Python Worker (Pyodide), Cloudflare D1 and static assets. It uses synthetic records and does not connect to real employee accounts.

> **DEMONSTRATION MODE — fictional data only.** Password-reset requests require an explicit approval action and only record a simulation. No real account or password is accessed or changed.

## Features

- Pure-Python Multinomial Naive Bayes classification with additive smoothing, posterior confidence and a low-confidence manual-triage route.
- TF-IDF/cosine knowledge ranking over title, category, symptoms, keywords and body, with a threshold and matched-term explanation.
- Jaccard duplicate candidates from at most 30 recent tickets. A match is a human-review hint; tickets are not merged or discarded.
- Explainable priority rules and category-to-team routing.
- D1 persistence for tickets, fictional employees, curated articles, simulated reset requests, approvals, audit events and evaluation snapshots.
- Eight examiner scenarios, a responsive portal, audit history and local reproducible evaluation data.
- Honest integration status: Jira, Slack and Notion are not configured. The local knowledge corpus is not synchronized from Notion.

## Project layout

```text
src/worker.py                 Cloudflare Python Worker API
src/engine/                   Classification, retrieval and evaluation
src/services/d1.py            D1 repository and versioned seed
src/services/demo.py          Fictional sample corpus and local workflow harness
src/web/                      Static examiner portal
data/                         Locked evaluation cases and measured snapshot
migrations/                   Existing D1 schema migrations (already applied remotely)
scripts/update_evaluation.py  Regenerate metrics and documentation locally
tests/                        Unit and fake-D1 contract tests
docs/                         Architecture, setup, examiner guide, limits and results
```

## Local checks

Requires Python 3.11+. The unit suite uses the standard library and a recording fake D1 binding; it does not need a local database, Docker or paid APIs.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/update_evaluation.py
```

See [installation](docs/installation.md) for running the Python Worker. Do not enable the remote D1 binding until you intend to write the fictional seed records to the existing database.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | D1 binding and configured integration status |
| GET | `/api/overview` | Tickets, curated articles, scenario catalogue, reset state and audit events |
| GET / POST | `/api/tickets` | List or analyze a request; persists a ticket when policy requires human work |
| GET | `/api/knowledge?q=...` | List or rank article candidates |
| POST | `/api/password-reset` | Verify a fictional employee and create a pending simulation request |
| POST | `/api/password-reset/{id}/approve` | Record human approval and simulated completion |
| GET | `/api/evaluations` | Read a versioned evaluation snapshot from D1 |
| GET | `/api/adapters` | Report Jira, Slack and Notion as unconfigured |

Inputs use parameterized SQL, validation, size bounds and generic database errors. Write endpoints have a best-effort per-isolate abuse limit; it is not a substitute for distributed rate limiting or authentication.

## D1 configuration

`wrangler.toml` references the existing binding `DB` and database `smart-it-service-desk-demo`. The checked-in `0001` and `0002` migrations are already applied remotely. The current idempotent demo seed version is `demo-v4`; its knowledge upserts preserve unrelated rows. No deployment or migration is performed by the test suite.

## Evaluation

Evaluation cases in `data/evaluation_cases.json` are separate from the classifier's training corpus. Run the command above to regenerate [the reported results](docs/evaluation-results.md) and machine-readable snapshot. They are small, authored examples—not independent enterprise validation. Local timing is Python wall time and does not measure Cloudflare CPU.

## Safety and scope

The public educational demo has no login or approval authorization. Use fictional data only. Approval is an examiner click plus a supplied display name, not verified identity. Do not use this as a production service desk. See [limitations](docs/limitations.md), [examiner guide](docs/examiner-guide.md), [architecture](docs/architecture.md) and [deployment notes](docs/deployment.md).
