# Cloudflare hourly trigger (not in use)

> The live visitor count is separate, and is in use: see [live-counter](live-counter/README.md).

`hourly-trigger.js` is a [Cloudflare Worker](https://developers.cloudflare.com/workers/) that presses the **Run workflow** button on the "Check job feeds" GitHub workflow (`.github/workflows/track.yml`) at :17 past every hour.

**Status: unused.** It has never been deployed. Nothing in this repo runs it, and Cloudflare isn't needed for the site to work. The site's Cloudflare Web Analytics (a script at the bottom of `site/index.html`) is a separate thing and doesn't depend on this folder.

## Why it exists

GitHub's own `schedule:` trigger is best effort. In early December 2026 it started about 5 of the expected hourly runs over 3 days, at random times. Cloudflare's cron triggers are punctual, so a Worker that starts the workflow through GitHub's API makes GitHub Actions run every hour.

It was written for when GitHub Actions was the main runner. The tracker then moved to a computer that runs it on its own schedule (see `deploy/macos/` and `deploy/fedora/`), so the Worker was never needed.

## When to use it

Deploy it if GitHub Actions becomes the main hourly runner again. Without it, expect long gaps between runs.

## Setup

In the Cloudflare dashboard (the free plan is enough):

1. **Workers & Pages → Create → Worker.** Replace its code with `hourly-trigger.js`, then deploy.
2. **Settings → Variables and Secrets → Add**, type *Secret*, name `GITHUB_TOKEN`. The value is a fine-grained GitHub token:
   - GitHub → Settings → Developer settings → Fine-grained tokens → Generate.
   - Repository access: only `jesseddy/sydney-design-jobs`.
   - Permissions: **Actions: Read and write** (nothing else).
   - Note the expiry date. When the token expires the runs stop, so put a reminder in your calendar to replace it.
3. **Settings → Triggers → Cron Triggers → Add:** `17 * * * *`.
4. Check it worked: after the next :17, a "Check job feeds" run started by `workflow_dispatch` should appear on the repo's Actions tab. Errors show in the Worker's **Logs**.

The token lives only in Cloudflare; never put it in this file or the repo.

Notes:

- Runs it starts use the workflow's default inputs, so `skip_systems` is `workday` unless you change its `default:` in `track.yml`.
- Turn off the Mac's schedule first (`deploy/macos/uninstall.sh`); there should be one automatic writer. You can also put a `schedule:` back in `track.yml` as a weak backup: runs queue one after another (the workflow's `concurrency` group), so an extra run only costs a few minutes of Actions time.
- If the repo is renamed or moved, update the `WORKFLOW` URL at the top of `hourly-trigger.js` and redeploy.

## Removing it

If you deployed it and no longer want it, delete the Worker in the Cloudflare dashboard (or just its cron trigger), and revoke the GitHub token.
