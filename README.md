# Sydney design jobs tracker

Checks company job feeds every hour and records every new UX / product design role in Sydney (or remote in Australia), with the time it was first seen. It reads company job systems directly: no Seek, no LinkedIn, no recruiters.

This is step one of a free job board. It's also how to test the hypothesis that companies post on their own sites before LinkedIn.

## How it works

- `companies.csv` lists the employers, one per line: `name,type,careers_url,system,slug,notes`. Employers with no system yet are kept as a record of what has been checked; they don't appear on the web page.
- `site/index.html` is the web page. Double-click it to open it in your browser. It reads `site/data.js`, which the tracker rewrites on every run. It uses [Pico CSS](https://picocss.com) for styling.
- `tracker/sources/` has one small module per job system (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Teamtailor, Workday, Oracle, SuccessFactors, Avature, Gem, Employment Hero's careers widget and its public jobs board, Phenom, Breezy, BambooHR, and a general "sitemap" module for sites with no feed, used for NAB and, as "attrax", Endeavour), plus one for Atlassian's own careers listing. The sitemap module lists every job from the site's sitemap, then opens design-looking roles to read their exact title, location and posting date from the page's JobPosting data. Employment Hero's widget is used by many Australian companies: to add one, find `data-org-id` in the widget script on its careers page and use that as the slug. The Avature module reads search result pages rather than a feed, so it's the most likely to break if Woolworths or Macquarie redesign their careers sites.
- `tracker/filters.py` decides what counts as a Sydney design role. The word lists are at the top of the file.
- `.github/workflows/track.yml` runs it every hour on GitHub and commits any changes in `data/`.

Nothing to install: it uses only Python's standard library.

## The data

`data/jobs.json` holds every matching role ever seen (`data/jobs.csv` is the same thing, which GitHub shows as a table):

| Field | Meaning |
|---|---|
| `first_seen` | When the tracker first saw it (UTC). Accurate to within about an hour. |
| `posted_at` | The company's own posting date, if the feed gives one. |
| `closed_at` | When it dropped out of the feed (filled, or taken down). Empty while open. |
| `seeded` | `true` if the role was already up the first time a company was checked. For these, `first_seen` is only when tracking started, so leave them out of any timing comparison. |
| `company`, `title`, `location`, `url`, `id` | What they say. |

`data/status.json` shows whether each feed worked on the last run. If a feed fails 3 runs in a row, the GitHub run fails and GitHub emails you.

### Daily trends

Every full run also saves today's numbers (Sydney date). Each run overwrites today's rows, so the last check of the day is the one that stays; days the Mac was off are missing.

- `data/daily.csv`: one row per day. Column names start with `design` or `all` to say which roles they count.
  - Design roles (what the board lists): `open_design_roles` in total and by level, `new_design_roles`, `closed_design_roles`, `companies_hiring_designers`, `median_days_design_open`, and `median_days_to_first_seen` (days from a design role's posted date to when we first saw it).
  - All roles of every kind in Sydney at the companies we track: `all_sydney_roles`, `companies_with_sydney_count` (companies whose total we can count), and `design_share_of_sydney_pct`.
  - Context: companies tracked, paused and failing.
- `data/daily_companies.csv`: one row per company per day, with `all_sydney_roles`, `open_design_roles` and whether its feed worked. Each run overwrites these counts in `status.json`, so this file is the only record of them over time.

Role numbers for days before the snapshot existed can be rebuilt from `jobs.json` with `python3 -m tracker.snapshot --backfill`. Those rows say `backfilled` and have no `all_sydney_roles` totals. When reading trends, check `companies_tracked`: adding companies makes the totals jump.

## Setup on GitHub

1. Create a new repository on your personal account, e.g. `sydney-design-jobs`. Public is simplest: Actions minutes are free and unlimited for public repos. (Private also works: an hourly run uses about 720 of the 2,000 free minutes a month.)
2. Push this folder to it.
3. On the repo's **Actions** tab, enable workflows if asked, open **Check job feeds** and click **Run workflow** to do the first run now.
4. The first run "seeds" every company: roles already up are recorded with `seeded: true`. From the next hour on, new roles appear with `seeded: false`.

Things to know about GitHub's scheduler:
- Hourly runs can start 5 to 30 minutes late when GitHub is busy. Fine for this.
- GitHub turns off scheduled workflows in a repo with no activity for 60 days. The tracker's own commits count as activity, but if it ever goes quiet, re-enable it on the Actions tab.

## Run it every hour on your Mac

The tracker is set up to run at 17 minutes past every hour using launchd, the Mac's built-in scheduler. It only runs while the Mac is awake. If the Mac was asleep at :17, it runs once when it wakes, so roles posted overnight get a "first seen" time from when you next open the laptop.

```bash
./schedule/install.sh
```

starts the schedule (run it again after moving the project folder), and

```bash
./schedule/uninstall.sh
```

stops it. Each run's output is added to `schedule/tracker.log`.

## Run it by hand

```bash
python3 -m tracker
```

Then open (or reload) `site/index.html` in your browser:

```bash
open site/index.html
```

Other options:

```bash
python3 -m tracker --dry-run --debug
```

`--site-only` rebuilds the page data without checking any feeds (useful after editing `companies.csv`). `--dry-run` writes nothing. `--debug` also lists design roles that were dropped because of their location, which is how to spot a filter that's too strict. `--only canva` checks one company.

## Adding an employer

Find which job system it uses (open a job on its careers page and look at the link: `boards.greenhouse.io/…`, `jobs.lever.co/…`, `jobs.ashbyhq.com/…`, `jobs.smartrecruiters.com/…`, `apply.workable.com/…`, `….myworkdayjobs.com/…`, or a Teamtailor site). Then add one line to `companies.csv`:

```
Culture Amp,Product / SaaS,https://www.cultureamp.com/careers,greenhouse,cultureamp,
```

To list an employer on the page before it's tracked, leave `system` and `slug` empty:

```
Google (Sydney),Big tech,https://careers.google.com/locations/sydney/,,,
```

For Workday, the slug is the host and site name from the careers URL. For `https://cba.wd3.myworkdayjobs.com/CommBank_Careers` it's `cba.wd3.myworkdayjobs.com/CommBank_Careers`. The tracker asks Workday for Australian jobs only, and opens each design role to get its real locations and posting date.

Run `python3 -m tracker --dry-run --only cultureamp` to check the feed loads and is the right company.

A new job system (Gem, say) needs a new module in `tracker/sources/` with a `fetch(slug)` function, added to `tracker/sources/__init__.py`.

## Feed check, 28 Nov 2026

| Employer | Result |
|---|---|
| Block, Culture Amp, Eucalyptus, Stripe, Immutable, Megaport, PEXA, Airwallex, SiteMinder, Xero, Lightspeed, Judo Bank, Rokt, Nuix | Feed works and is the right company. |
| hipages | Works, but the slug is `hipagesgroup`, not `hipages`. |
| Deputy | It's on Lever (`deputy`), not JobAdder. Only 1 job listed, so confirm it's their main board. |
| Canva | Right company. On 28 Nov it had only ~33 openings, all on this feed: lifeatcanva.com lists the same SmartRecruiters jobs. (An earlier note here wrongly called it partial.) |
| Thoughtworks | Right company, but this Ashby board had no Australian roles. AU hiring is probably elsewhere. |
| Zip | **Wrong company.** Ashby `zip` is Zip HQ, a US procurement startup. Commented out. |
| LEAP | **Wrong company.** Ashby `leap` is a US health company. Commented out. |

On the first test run it found 4 Sydney design roles: Airwallex (2), Eucalyptus, SiteMinder.

## Untracked employers, 28 Nov 2026

| Group | Employers |
|---|---|
| Added since: Workday | Commonwealth Bank, Zendesk, MECCA, Accenture, Salesforce |
| Added since: systems already supported | Tyro (Teamtailor), SEEK (SmartRecruiters) |
| Added since: own modules | Atlassian (its careers listing), Westpac (Oracle) |
| Added since: more modules | ANZ (SuccessFactors RSS, full list with `rows=`), Macquarie and Woolworths (Avature search pages), Linktree (Gem), LEAP Legal Software (Workable) |
| Readable page, few design roles | Google (results page holds the job data; no Sydney design roles on 28 Nov) |
| Added after a second browser check | NAB (sitemap + JobPosting data; Akamai doesn't block it), IAG (Phenom pages carry job data) |
| Hard | Slalom (Phenom, but its server refuses connections from this Mac's built-in Python and curl), TikTok (own system) |
| Blocked | NSW Government (Cloudflare bot check) |

## From the LinkedIn check, 28 Nov 2026

Added: Mable, Blinq and Coates Group (Lever), Qantas (SmartRecruiters). Not findable: Clove (LinkedIn-only ad), Weel (site blocks automated checks).

Dates differ between company sites and LinkedIn: Coates Group's role went up on its own site 19 Oct but LinkedIn says about 14 Nov, and Mable's has been on its site since April while LinkedIn says 3 weeks. LinkedIn's "posted X ago" seems to reset when an ad is reposted or promoted, so for the proof step compare the tracker's `first_seen` with the first time you actually see the role on LinkedIn.
| Added after a browser check | Zip Co (Greenhouse `zipcolimited`), Suncorp (Oracle), Harrison.ai (Ashby `Harrison.ai`), Employment Hero (its careers widget), Endeavour Group (Attrax sitemap) |
| Unknown | APS Jobs (own job site), NSW Government (blocked by a bot check), Red Energy (careers page 404s) |

## Proof step (manual)

To test whether roles appear here before LinkedIn:

1. Pick 15 to 20 roles from `data/jobs.csv` with `seeded` = `False`.
2. A day or two after `first_seen`, search LinkedIn Jobs for the same role. Don't scrape it; just look.
3. Add a row to `data/proof_log.csv`: the LinkedIn link, when you checked, the "posted X ago" text, and the applicant count.

Comparing `first_seen` with "posted X ago" shows which went up first. The applicant count shows how much head start that's worth.

## Company research, 29 Nov 2026

Added 26 companies from a research list (see the "Added 29 Nov" block in `companies.csv`), including MYOB, Iress, BJAK, Procreate, REA Group (Workday), ABC (sitemap module), Optus and amaysim (Singtel Group, SuccessFactors) and SafetyCulture (now Mitti, Ashby). Not added: Stake (Breezy), Slyp (HiBob) and Shippit (BambooHR) need new modules; Moroku has no job system.

Requests are now made one at a time per site, and "429 Too Many Requests" responses are retried with a back-off. Workable started rate-limiting after a lot of testing on 29 Nov; it should clear on its own.

## Company research, round 2 (29 Nov 2026)

Added 10 more: Weel, Constantinople, Nearmap, Riot Games, Nine (sitemap module), Envato, Go1, Colonial First State (Oracle), Betashares and Fitness Passport. The last two use Employment Hero's public jobs board rather than its widget, read by a new `ehjobs` module (slug is the part after `employmenthero.com/jobs/organisations/`). HCF was already tracked.

## Added 30 Nov 2026

- **Zurich**: SuccessFactors (`www.careers.zurich.com`). zurich.com itself blocks automated visits, but the job site is separate and open.
- **Google (Sydney)**: new `google` module. Google's careers site has no feed, but each results page carries its 20 jobs as data inside the page (the `ds:1` block), which the module reads page by page. Slug is the location to search (`Sydney`, no commas). Includes DeepMind and YouTube roles.
- **Silicon Quantum Computing** (sqc.com): new `careerspage` module, for companies that list roles straight on their own careers page. Slug is the page without https:// (`sqc.com/careers`). The careers page is the list of open roles; each role page's JobPosting data gives the title, date and location, with the page's Organization address used for the city when the posting only says "AU". "General Application" pages are skipped.
- **Workyard**: new `manatal` module for Manatal career pages (`<slug>.careers-page.com`). Slug is the subdomain (`workyard`). It reads the job cards on the careers page, which carry each job's id, title and location. Manatal shows no posting date. Workyard also has an Ashby board, but it held only one older non-design role, so Manatal is tracked.
- **Ecommerce Equation**: not tracked. No careers page and no job board on Greenhouse, Lever, Ashby, Workable, Teamtailor, Breezy, BambooHR or Employment Hero.
- **NSW Government** (iworkfor.nsw.gov.au) is behind a Cloudflare bot check, so it stays untracked.

## Role dates on the page

Each role is grouped and labelled by one date, best first:

1. **Posted**: the company's own posting date.
2. **Updated**: when the company last updated the posting, for feeds that give only that (Atlassian).
3. **Found**: when we first saw it, for roles that appeared after we started checking the company. We check hourly, so this is within an hour of the role going up.

Roles with none of these (for example a Manatal role that was already up when we first checked the company) go in the "Date not listed" card, which sits second, after "Posted this week", so they aren't buried.

## "Proceed with caution" flags

`cautions.csv` holds short notes about companies whose hiring process candidates have reported concerns about (one row per company: heading, summary, source link and date). Every role from that company gets an orange flag and "Proceed with caution" beside its posted date; clicking it opens a panel with the note, its source and general safety tips. Adding or removing a warning is one line; run `python3 -m tracker --site-only` (or wait for the next hourly run) to update the page.

Keep the wording factual: say what has been reported and link the source, rather than calling a company a scam. A company whose own listings are fraudulent should be removed from `companies.csv` instead.

## Looks

The page has one look: one bordered column with light hairlines, a large title with the mark, and roles and companies as two ruled columns with no cards. Its styles are a base layer plus the framed layer scoped to `html.style-frame` at the end of the stylesheet in `site/index.html`; the `<html>` element always has that class. (An earlier card look, `?style=classic`, was removed on 1 Dec 2026.)

The tuner (`?tune`) starts from the page’s values. “Copy CSS values” copies an `html.style-frame { … }` block to paste over the design values block near the end of the styles. Colour controls edit whichever theme is showing: switch with the light/dark button in the top bar (the page reloads so the panel shows that theme’s colours). Sizes, spacing and weights are shared. “Copy CSS values” in the dark theme copies just the dark colours, to paste over the framed look’s dark design values block (`html.style-frame[data-theme=dark]`).

## Still to do

- Slyp (HiBob): its careers data needs a browser session, so it isn't tracked.

- Find feeds for: Thoughtworks Australia, and the "Unknown" group above.
- Put the page online (it already works locally: `site/index.html`).

## New-role feeds

Every run also writes `site/new.json` and `site/feed.xml` (`tracker/feeds.py`). Both list design roles the tracker found after it started watching their company (not the ones already up on day one), still open, first seen in the last 14 days, newest first. `new.json` is for assistants on a schedule (“check this URL and tell me what’s new”); each role has a stable `id` and a `first_seen` time to compare. `feed.xml` is the same list as RSS. Set `SITE_URL` (in `tracker/feeds.py` or as an environment variable) once the site has its address, so the feed’s links are complete.

## Remote across Australia

Some companies let people work remotely anywhere in Australia, but their postings only name a city (Linktree lists Melbourne and says in the description you can work fully remote). Add `remote across Australia` to the company's notes in `companies.csv` and its Australian roles count, shown as e.g. "Melbourne / Remote". Their Sydney job count then includes all their Australian roles. Check the posting text before adding it: "remote" in a description often means remote for US staff only.
