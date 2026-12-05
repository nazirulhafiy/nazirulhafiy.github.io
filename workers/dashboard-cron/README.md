# hafiy-dashboard-cron

Cloudflare Worker that starts the `dashboard data` GitHub Actions workflow on `main` every day at 22:00 UTC (06:00 MYT).

GitHub’s own `schedule:` trigger on `.github/workflows/dashboard-data.yml` has never fired for this repository, so this Worker is the primary daily trigger. The workflow’s `cron: "0 22 * * *"` stays as a secondary; manual `workflow_dispatch` remains the fallback.

## Secret

| Name | Purpose |
| --- | --- |
| `GH_DISPATCH_TOKEN` | Fine-grained personal access token for this repo only, with Actions read/write. Used to call the workflow_dispatch API. Expires around December 2027 — renew before then. |

## Deploy

From this directory (requires Wrangler and a Cloudflare account that can own `hafiy-dashboard-cron`):

```sh
wrangler deploy
wrangler secret put GH_DISPATCH_TOKEN
```

Deploy is manual (not CI). Nazirul owns the Worker and secret in Cloudflare.
