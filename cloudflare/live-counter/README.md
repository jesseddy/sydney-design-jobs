# Live visitor count

`live-counter.js` is a small Cloudflare Worker (free plan) that counts how many people have the job board open right now and how many visits it's had today, Sydney time. The site shows the numbers beside "About the site", only in the owner's browser.

- **What it stores:** a random id per open tab and when it was last heard from. Ids from earlier days are deleted when the next day's first visit arrives. No addresses, cookies or browser details.
- **What the site does:** a script near the end of `site/index.html` sends "still here" every 30 seconds while the tab is in view. A tab stops counting after 75 seconds of quiet.
- **Who can read it:** only someone with the key. It's a Cloudflare secret (`VIEW_KEY`), with a copy on the owner's Mac in `~/.config/sydney-design-jobs/`. Never put it in this repo.
- **If it's down:** nothing shows and the job board carries on.

## Using it

Open the private link (`…/#live=KEY`) once in each browser. That browser remembers the key, shows the count and stops being counted. Open the site with `#live=off` to forget it.

## Changing it

From this folder: `npx wrangler deploy`. To replace the key: `npx wrangler secret put VIEW_KEY`, then open a new private link in each browser. To remove it all: `npx wrangler delete`, then take the script out of `site/index.html`.

To try it locally: `npx wrangler dev --port 8787 --var ALLOWED_ORIGIN:http://127.0.0.1:8798 --var VIEW_KEY:test`, serve `site/` on 127.0.0.1:8798, and open `/?live-test#live=test`.
