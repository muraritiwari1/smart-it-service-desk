# Test methodology

## Unit and binding-contract suite

Run `python3 -m unittest discover -s tests -v`. Pure Python tests cover all eight portal scenarios, posterior/abstention, TF-IDF ranking, duplicate candidates, risk and priority behavior, the workflow harness, and evaluation metric construction. A recording fake D1 binding verifies bound SQL, idempotent seed batches, CRUD query paths, ticket and audit writes, conditional password-reset approval, approval history, evaluation serialization, malformed input, missing binding, rate limit and generic database errors. This is not a D1 emulator.

## Algorithm evaluation

`data/evaluation_cases.json` is separate from the training examples in `src/engine/intelligence.py`. Run `python3 scripts/update_evaluation.py` to recompute classification accuracy/per-class and macro precision/recall/F1, retrieval top-1 and hit@3, duplicate precision/recall/F1, priority accuracy, ticket workflow pass rate, password-reset workflow pass rate, and local elapsed wall time. The case set is small and hand-authored rather than blind or externally validated; results must be presented as a prototype diagnostic. Do not edit the held-out cases to improve scores.

## Worker integration tests

The supported command is `uv run pywrangler dev`. A real remote-D1 run requires temporary `remote = true` on the existing D1 binding in `wrangler.toml`, an authenticated Wrangler session, and sends fictional records to the existing database. Existing migrations are already applied and must not be rerun. Restore the configuration afterwards. This test command itself does not deploy. Report remote HTTP testing separately from unit tests; do not describe fake-binding tests as a live test.

## Portal checks

Open the Worker local URL and check the visible demo banner, health status, eight scenario buttons, ticket analysis reasons, article links, reset approval confirmation and audit history. The `Duplicate incident` scenario adds a fictional high-priority VPN baseline ticket only when no VPN ticket exists, then pre-fills the second incident for explicit submission. This lets the examiner see a duplicate candidate on a fresh demo database.
