// Cloudflare Worker that starts the "Check job feeds" workflow on GitHub every hour.
//
// GitHub's own schedule is best effort (runs can be late or skipped), so this presses the
// workflow's "Run workflow" button on a Cloudflare schedule instead, which is far more punctual.
//
// Setup (in the Cloudflare dashboard, not deployed from this repo):
//   1. Create a Worker and paste this file in as its code.
//   2. Add a secret named GITHUB_TOKEN: a fine-grained GitHub token limited to the
//      jesseddy/sydney-design-jobs repo, with "Actions: Read and write" permission.
//   3. Add a cron trigger: 17 * * * *  (every hour at :17)
// The token lives only in Cloudflare. Never put it in this file.

const WORKFLOW =
  "https://api.github.com/repos/jesseddy/sydney-design-jobs/actions/workflows/track.yml/dispatches";

export default {
  async scheduled(event, env, ctx) {
    const res = await fetch(WORKFLOW, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "sydney-design-jobs-hourly-trigger",
      },
      body: JSON.stringify({ ref: "main" }),
    });
    // GitHub answers 204 when the run has been queued. Anything else shows in the Worker's logs.
    if (!res.ok) throw new Error(`GitHub answered ${res.status}: ${await res.text()}`);
  },
};
