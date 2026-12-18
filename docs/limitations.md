# Known limitations

- This is a public educational prototype with no user authentication or authorization. The per-isolate write limiter is best effort, resets with an isolate, and is not distributed abuse protection. Do not expose real personal, employer or credential data.
- The examiner approval is an explicit button and a supplied display name, not identity verification. The only password-reset action is a fictional simulation; no real password/account is touched.
- Jira, Slack and Notion are not configured. The knowledge base is a locally curated copy of the requested topics, not a live Notion sync. No real integration data is used.
- The Naive Bayes training corpus and locked evaluation set are small and synthetic. The final held-out sample currently shows classification abstentions, especially for security wording and novel paraphrases. Scores must not be generalized to service-desk workload. See [evaluation results](evaluation-results.md).
- TF-IDF and Jaccard are lexical methods; synonyms and semantic paraphrases may be missed. Duplicate candidates are not automatic merges.
- Priority rules depend on what the requester supplies. Unprovided impact/urgency values default to standard individual priority. Human review remains necessary.
- A fictional employee ID is a simulation lookup, not identity proof. Evaluation workflow passes are local service-harness checks, not a live D1 business process.
- Request rate limiting is isolate-local; it cannot protect against distributed traffic or guarantee a global quota.
- The evaluation duration is local Python wall time and not Worker CPU time. Real CPU usage can vary by Pyodide and D1 runtime. The app avoids calculating the full benchmark on an HTTP request, bounds candidate/read counts and keeps text limits small, but actual route CPU still needs observation on Cloudflare.
- Free-tier usage and limits can change. As checked on 18 Dec 2026, Cloudflare documents Workers Free at 100,000 requests/day and 10 ms CPU/request, and D1 Free at 50 query subrequests/invocation, 5 million rows read/day, 100,000 rows written/day, 500 MB per database and 5 GB storage/account. See the [Workers](https://developers.cloudflare.com/workers/platform/limits/) and [D1](https://developers.cloudflare.com/d1/platform/limits/) limit pages.
- Public production deployment is not complete. A deployment needs explicit user approval.
