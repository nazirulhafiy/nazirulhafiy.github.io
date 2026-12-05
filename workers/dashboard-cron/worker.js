// hafiy-dashboard-cron: Cloudflare Worker that starts the `dashboard data`
// GitHub Actions workflow on main every day at 22:00 UTC (06:00 MYT).
// GitHub's own `schedule:` trigger never fired for this repo, so this Worker
// is the primary trigger. Secret: GH_DISPATCH_TOKEN (fine-grained PAT,
// this repo only, Actions read/write).
const REPO = "nazirulhafiy/nazirulhafiy.github.io";
const WORKFLOW = "dashboard-data.yml";

async function dispatch(env) {
  const res = await fetch(
    `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "hafiy-dashboard-cron",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: "main" }),
    },
  );
  if (res.status !== 204) {
    throw new Error(`workflow_dispatch failed: ${res.status} ${await res.text()}`);
  }
  console.log("workflow_dispatch accepted (204)");
}

export default {
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(dispatch(env));
  },
};
