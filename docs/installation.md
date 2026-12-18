# Installation and local development

## Standard-library checks

Use Python 3.11 or newer. These checks do not need a local database, external API key, Docker or package install:

```sh
python3 -m unittest discover -s tests -v
python3 scripts/update_evaluation.py
```

For a static-only visual preview, use `python3 -m http.server 8000 --directory src/web`. API calls need the Worker runtime and a D1 binding.

## Python Worker development

The project pins the supported `workers-py` tooling through `uv.lock`. With `uv` installed and dependencies available, start local development with:

```sh
uv run pywrangler dev
```

For development requests to use the **existing remote D1** rather than a local database, temporarily add `remote = true` to the existing `[[d1_databases]]` entry in `wrangler.toml`, then restore the file after the session. Do not use `wrangler dev --remote` for this Python Worker. No migration command is needed: the existing migrations have already been applied.

The first request with remote D1 enabled runs the versioned `demo-v4` seed batch. It upserts the curated article IDs and adds only fictional examples. Avoid sending non-fictional input.
