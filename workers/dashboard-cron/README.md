# hafiy-dashboard-cron

Cloudflare Worker that starts the `dashboard data` GitHub Actions workflow on `main` every day at 22:00 UTC (06:00 MYT).

This Worker is the only daily trigger: it calls `workflow_dispatch` on `.github/workflows/dashboard-data.yml`. That workflow has no GitHub Actions `schedule:`; manual `workflow_dispatch` remains the fallback.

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
