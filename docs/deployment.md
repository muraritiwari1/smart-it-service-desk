# Deployment

## Current state

The project is configured for the existing Python Worker, static asset binding and D1 binding `DB` at `smart-it-service-desk-demo`. The existing database ID is already in `wrangler.toml`. The two migrations are already applied remotely. This project update has not deployed a Worker, created a Cloudflare resource or changed account settings.

## After explicit deployment approval

1. Review the current `wrangler.toml`, source, free-tier limits, and the public-demo security limitations.
2. Confirm that the existing `DB` binding points at the intended existing database. Do not create a replacement database or apply migrations again.
3. Use the supported Python Workers command:

   ```sh
   uv run pywrangler deploy
   ```

4. Record the deployment output and test the actual workers.dev URL, including `/api/health`, `/api/knowledge`, ticket flow and simulated password-reset approval.
5. Verify the public page labels fictional data and unconfigured adapters correctly.

No deployment was authorized in the current request, so these steps have not been run. Never enter payment details or upgrade for this zero-cost project. Free-plan limits are provider limits, not uptime guarantees.
