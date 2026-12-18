# System architecture

## Runtime flow

```text
Examiner browser
  ├─ Static Assets: responsive portal
  └─ Python Worker (Pyodide)
       ├─ validates bounded JSON and applies a local write-abuse limit
       ├─ intelligence: Naive Bayes, TF-IDF, Jaccard, priority rules and routing
       └─ DB binding → Cloudflare D1
```

The engine is ordinary Python and can be evaluated outside the Worker. The request path limits the duplicate search to 30 recent tickets, article reads to 200 rows, and UI lists to 100. Request bodies are capped at 16 KiB and text values at 2,000 characters. The bundled evaluation is read from D1 rather than recomputed in an HTTP request, to avoid a full benchmark calculation in the Workers Free 10 ms CPU budget.

## Intelligence

- **Classification:** multinomial Naive Bayes with Laplace smoothing over a small, labeled fictional corpus. Normalized posterior probabilities are returned. Predictions below 0.48 are surfaced as `unknown` and sent for manual triage. Labels: `identity_access`, `endpoint`, `network`, `software`, `hardware`, `security`, `unknown`.
- **Priority:** independent rules over explicit impact/urgency, affected-user count, service criticality and explicit security/outage signals. Each result includes a reason. The inputs are optional; missing impact defaults to standard individual priority.
- **Retrieval:** TF-IDF term weights and cosine similarity use article title, category, symptom terms, keywords and body. Candidates below 0.14 are omitted. Each included article returns matched terms and a short reason.
- **Duplicate candidates:** Jaccard similarity over normalized token sets and a threshold of 0.42, bounded to 30 most recent tickets. A match creates/reports a ticket for human review and never merges or discards records.
- **Routing:** identity → Identity Support; endpoint → Endpoint Management; network → Network Support; software → Workplace Support; hardware → Desktop Support; security → Security Operations; unknown → Service Desk.
- **Decision policy:** high-risk/unknown/no-relevant-article requests become tickets. A confident lower-risk request with a relevant article may be answered with self-service guidance. Security signals, broad outage, sensitive identity/permission actions and duplicate candidates require human review.

## D1 schema roles

| Table | Use |
|---|---|
| `tickets` | Analyzed incidents, assigned team, priority and status |
| `employees` | Fictional employee records used only by the reset simulation |
| `knowledge_articles` | Curated project copy, including symptoms and an HTTPS source URL in `keywords` |
| `password_reset_requests` | Pending and simulated reset state |
| `approval_history` | Append-only examiner decision record |
| `audit_events` | Workflow activity history |
| `evaluation_results` | Versioned machine-readable evaluation snapshot |
| `seed_state` | `demo-v4` marker for idempotent demo data seeding |

All user-provided SQL values use prepared statements and bound parameters. D1 batches seed employee records, knowledge upserts, the evaluation snapshot and seed marker. Re-running after `demo-v4` exists does not re-seed. Article IDs are safely upserted; unrelated article rows are retained. The existing migration files are ordered and are not changed by this work.

## Password reset simulation

Only the two fictional directory IDs are accepted. An examiner must explicitly approve a pending request. A conditional status update prevents repeat approval; approval and audit rows are written. The response and UI say that no actual account or password changes.

## API routes

See the API table in [README](../README.md#api). Jira, Slack and Notion return `not configured`; no integration call is made. D1 contains a curated local knowledge copy; Notion synchronization is not implemented.

## Runtime budget

The published Workers Free limits currently list 100,000 requests per day and 10 ms CPU per HTTP request. D1 currently lists 50 query subrequests per invocation, 5 million rows read/day, 100,000 rows written/day, 500 MB per free database and 5 GB storage per account. The application uses bounded reads and no external API calls. These limits can change and this project has not measured actual Cloudflare CPU for every route. See [Cloudflare Workers limits](https://developers.cloudflare.com/workers/platform/limits/) and [D1 limits](https://developers.cloudflare.com/d1/platform/limits/).
