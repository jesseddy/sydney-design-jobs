# Sydney design jobs tracker

Checks company job feeds every hour and records every new UX / product design role in Sydney (or remote in Australia), with the time it was first seen. It can run boards for more cities from the same feeds (see [Cities](#cities)). It reads company job systems directly: no Seek, no LinkedIn, no recruiters.

This is step one of a free job board. It's also how to test the hypothesis that companies post on their own sites before LinkedIn.

## How it works

- `companies.csv` lists the employers, one per line: `name,type,careers_url,system,slug,notes`. Employers with no system yet are kept as a record of what has been checked; they don't appear on the web page.
- `site/index.html` is the web page. Double-click it to open it in your browser. It reads `site/data.js`, which the tracker rewrites on every run. It uses [Pico CSS](https://picocss.com) for styling.
- `tracker/sources/` has one small module per job system (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Teamtailor, Workday, Oracle, SuccessFactors, Avature, Gem, Employment Hero's careers widget and its public jobs board, Phenom, Breezy, BambooHR, and a general "sitemap" module for sites with no feed, used for NAB and, as "attrax", Endeavour), plus one for Atlassian's own careers listing. The sitemap module lists every job from the site's sitemap, then opens design-looking roles to read their exact title, location and posting date from the page's JobPosting data. Employment Hero's widget is used by many Australian companies: to add one, find `data-org-id` in the widget script on its careers page and use that as the slug. The Avature module reads search result pages rather than a feed, so it's the most likely to break if Woolworths or Macquarie redesign their careers sites.
- `tracker/filters.py` decides what counts as a design role (word lists at the top of the file) and whether it's in a city. Each city's location rules live in `cities.json`.
- `tracker/__main__.py` fetches each company's feed once per run, then filters it for every city in `cities.json`, writing each city's `data/` files and page data.
- A Mac runs it every hour in Docker and pushes the results; see [Where it runs](#where-it-runs).

Nothing to install: it uses only Python's standard library, plus the `curl` program for Workday (already on macOS, most Linux systems and GitHub's servers). Workday's Cloudflare bot check challenges Python's own requests from Debian, Ubuntu and Fedora but lets curl through, so `tracker/http.py` sends Workday's requests through curl. Per-site rules (curl, and pauses between requests) are in the `SITES` table at the top of that file. Only mark a site `curl` after testing that curl gets through where Python doesn't.

## The data

`data/jobs.json` holds every matching role ever seen (`data/jobs.csv` is the same thing, which GitHub shows as a table):

| Field | Meaning |
|---|---|
| `first_seen` | When the tracker first saw it (UTC). Accurate to within about an hour. |
| `posted_at` | The company's own posting date, if the feed gives one. |
| `closed_at` | When it dropped out of the feed (filled, or taken down). Empty while open. |
| `seeded` | `true` if the role was already up the first time a company was checked. For these, `first_seen` is only when tracking started, so leave them out of any timing comparison. |
| `company`, `title`, `location`, `url`, `id` | What they say. |

`data/status.json` shows whether each feed worked on the last run. If a feed fails 3 runs in a row, the run fails: the iMac sends an alert to `ALERT_WEBHOOK_URL` (a GitHub Actions run would email you instead).

### Daily trends

Every full run also saves today's numbers (Sydney date). Each run overwrites today's rows, so the last check of the day is the one that stays; days the Mac was off are missing.

- `data/daily.csv`: one row per day. Column names start with `design` or `all` to say which roles they count.
  - Design roles (what the board lists): `open_design_roles` in total and by level, `new_design_roles`, `closed_design_roles`, `companies_hiring_designers`, `median_days_design_open`, and `median_days_to_first_seen` (days from a design role's posted date to when we first saw it).
  - All roles of every kind in Sydney at the companies we track: `all_sydney_roles`, `companies_with_sydney_count` (companies whose total we can count), and `design_share_of_sydney_pct`.
  - Context: companies tracked, paused and failing.
- `data/daily_companies.csv`: one row per company per day, with `all_sydney_roles`, `open_design_roles` and whether its feed worked. Each run overwrites these counts in `status.json`, so this file is the only record of them over time.

Other cities have the same files in their own folder (e.g. `data/melbourne/`), with `all_city_roles`, `companies_with_city_count` and `design_share_of_city_pct` in place of the `sydney` columns. Days are counted in each city's own time zone.

Role numbers for days before the snapshot existed can be rebuilt from `jobs.json` with `python3 -m tracker.snapshot --backfill` (add `--city melbourne` for another city). Those rows say `backfilled` and have no `all_sydney_roles` totals. When reading trends, check `companies_tracked`: adding companies makes the totals jump.

## Where it runs

- **A Mac (main).** A Mac checks every feed at :17 past each hour in a Docker container (`Dockerfile`, `docker/run.sh`), commits the results and pushes them to GitHub with a deploy key. Docker comes from Colima, and launchd starts each run. It can be a laptop that sleeps: a missed run happens when it wakes, so there are gaps while the lid is closed. An always-on machine (e.g. the spare iMac) gives hourly runs around the clock. Setup, alerts and troubleshooting: [deploy/macos/README.md](deploy/macos/README.md). The same container runs on Linux with a systemd timer: [deploy/fedora/README.md](deploy/fedora/README.md). Use one machine at a time.
- **GitHub Pages publishes the site.** Every push to `main` (including the Mac's) starts `.github/workflows/publish.yml`, which publishes the `site/` folder, including every city's subfolder.
- **GitHub Actions (manual fallback only).** `.github/workflows/track.yml` has no schedule. Run it by hand from the Actions tab (**Check job feeds** → **Run workflow**) when the Mac is off for a long time. By default it skips Workday, which has challenged Python from GitHub. Workday now goes through curl, so set `skip_systems` to `none` to try a full check. Don't give it a schedule while the Mac runs: two hourly writers commit the same generated files and their pushes conflict. GitHub's schedule was also unreliable (about 5 of 72 hourly runs over 3 days, Dec 2026); [cloudflare/README.md](cloudflare/README.md) has the fix if GitHub ever becomes the main runner.
- **Python straight on a Mac (old setup).** `./schedule/install.sh` runs `python3 -m tracker` hourly with launchd, without Docker; `./schedule/uninstall.sh` stops it. `deploy/macos/install.sh` replaces it, so don't run both.

The first run for a company (or a city) "seeds" it: roles already up are recorded with `seeded: true`. Roles found after that have `seeded: false`.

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

`--site-only` rebuilds the page data and city pages without checking any feeds (useful after editing `companies.csv`, `cautions.csv`, `cities.json` or `site/index.html`). `--dry-run` writes nothing. `--debug` also lists design roles that were dropped because of their location, which is how to spot a filter that's too strict. `--only canva` checks one company, `--workday` only the Workday companies, and `--city melbourne` one city (without it, every city in `cities.json`).

In Docker (same image as the iMac): `docker compose build`, then `docker compose run --rm tracker --dry-run --only canva`. Tests: `python3 -m unittest discover -s tests`.

## Adding an employer

Find which job system it uses (open a job on its careers page and look at the link: `boards.greenhouse.io/…`, `jobs.lever.co/…`, `jobs.ashbyhq.com/…`, `jobs.smartrecruiters.com/…`, `apply.workable.com/…`, `….myworkdayjobs.com/…`, or a Teamtailor site). Then add one line to `companies.csv`:

```
Culture Amp,Product / SaaS,https://www.cultureamp.com/careers,greenhouse,cultureamp,
```

To list an employer on the page before it's tracked, leave `system` and `slug` empty:

```
Google (Sydney),Big tech,https://careers.google.com/locations/sydney/,,,
```

For Workday, the slug is the host and site name from the careers URL. For `https://cba.wd3.myworkdayjobs.com/CommBank_Careers` it's `cba.wd3.myworkdayjobs.com/CommBank_Careers`. The tracker asks Workday for jobs in the cities' countries only (see `COUNTRY_IDS` in `tracker/sources/workday.py`). It opens each new design role to get its real locations and posting date, and reuses saved details for roles it already knows.

Run `python3 -m tracker --dry-run --only cultureamp` to check the feed loads and is the right company.

Every company is checked for every city. To limit one to some cities, add `cities: sydney` (or `cities: sydney, melbourne`) to its notes. Use this when the slug itself is tied to a place, like `Google (Sydney)`, whose slug is a location search.

A new job system (Gem, say) needs a new module in `tracker/sources/` with a `fetch(slug)` function, added to `tracker/sources/__init__.py`.

## Cities

One run fetches each company's feed once and filters it separately for each city in `cities.json`. Each city gets its own data folder, page, `new.json` and `feed.xml`. Sydney is the default city and keeps its original places (`data/`, `site/`, the `all_sydney_roles` columns), so nothing about the live Sydney board changed.

### Adding a city

1. Add an entry to `cities.json` (copy Sydney's and change it; the fields are below). Leave out `data_dir`, `site_dir` and `site_url` to get `data/<id>/`, `site/<id>/` and `<Sydney's address>/<id>`.
2. Add any companies only that city has to `companies.csv`, with `cities: <id>` in their notes. Add place-specific rows the same way, e.g. `Google (Melbourne),Big tech,…,google,Melbourne,cities: melbourne`.
3. Check it without writing anything: `python3 -m tracker --dry-run --debug --city melbourne`. Read the `(not Melbourne)` lines for roles the location rules wrongly dropped.
4. Run it for real (`python3 -m tracker --city melbourne`, or wait for the hourly run). The first run seeds every role as `seeded: true`, so the new board doesn't call a month of existing roles "new".
5. Open `site/melbourne/index.html` to check it, then commit `cities.json`, `companies.csv`, `data/melbourne/` and `site/melbourne/`.

| Field | What it's for |
|---|---|
| `id`, `name`, `title` | Short id (folder names, `--city`), display name, and page/feed title. |
| `country`, `country_codes` | Country name, and the values a feed's country field may hold (`au`, `australia`). Workday also needs the country in `COUNTRY_IDS`. |
| `city_pattern` | Regex for the city in a location ("sydney\|parramatta\|nsw…"). A match always counts. |
| `country_pattern`, `country_level_pattern` | Regexes for the country, and for wording that only says "somewhere in the country" ("Australia", "Multiple Locations"). Roles listed at country level only are kept. |
| `country_states_pattern` | States that place a job in the country (used for "remote across" companies). Leave out ambiguous ones: WA is also Washington. |
| `remote_note_phrase`, `remote_label` | Notes text that marks a company as remote across the country, and the label added to its roles. |
| `timezone`, `locale`, `rss_language` | Dates on the page, daily trend days, and feed language. |
| `site_url`, `data_dir`, `site_dir` | Where the board is published and its files go. `SITE_URL_<ID>` (e.g. `SITE_URL_MELBOURNE`) overrides `site_url`. |
| `count_field_prefix` | Leave out (gives `all_city_roles`). Only Sydney uses `sydney`, to keep its existing CSV columns. |
| `display` | Regexes the page uses to tidy locations: which states and countries to strip, which places to list first, and which countries count as "elsewhere". |

### City quirks

- **Roles listed at country level only, and companies marked "remote across Australia", appear on every board in that country.** The city isn't known, so each board keeps them.
- **City patterns need care.** Sydney's includes `nsw`. For Melbourne, `vic` and `victoria` are safe for Australian feeds, but "Victoria" is also a Canadian city and part of some Sydney suburb names. Run `--debug` and read what's kept and dropped.
- **Workday filters by country.** For a city outside Australia, add its Workday country id to `COUNTRY_IDS` in `tracker/sources/workday.py`. Without it, Workday sites are read whole, which for Accenture or Salesforce is many more requests.
- **Feeds that search by place** (Google, and check Avature's search pages) need one `companies.csv` row per city, scoped with `cities:`.
- **The sitemap module** guesses the country from the domain (`.com.au` → Australia) when a page doesn't say.

### The page template

`site/index.html` is the only page to edit; it's Sydney's page and the template for every other city. Each run (and `--site-only`) regenerates `site/<city>/index.html` from it with `tracker/sitegen.py`, so edits to the generated copies are overwritten. Images, fonts and `tune.js` stay in `site/` and the city pages link to them (`../images/…`).

The page reads its city settings (name, time zone, locale, location tidying) from `window.JOBS_DATA.city` in each city's `data.js`. The fixed text in the HTML (title, description, About text, structured data) is adapted by plain text swaps in `render_city_html()` in `tracker/sitegen.py`. **When you add or reword Sydney-specific text in the template, add a matching swap there**, or other cities' pages will say "Sydney". Check with `grep -i sydney site/melbourne/index.html` after `--site-only`. Some things are still Sydney-only: the About panel's photos (Sydney Harbour, a Sydney street) and the share image `images/og.png`, which has "Sydney" in it. Each board is a separate page, and there are no links between boards yet.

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
- Multi-city: links between city boards, per-city photos and share images (see [The page template](#the-page-template)).

## New-role feeds

Every run also writes `site/new.json` and `site/feed.xml` (`tracker/feeds.py`). Both list design roles the tracker found after it started watching their company (not the ones already up on day one), still open, first seen in the last 14 days, newest first. `new.json` is for assistants on a schedule (“check this URL and tell me what’s new”); each role has a stable `id` and a `first_seen` time to compare. `feed.xml` is the same list as RSS. Links in them use the board's public address: `SITE_URL` (environment variable) for Sydney, `SITE_URL_<ID>` or `site_url` in `cities.json` for other cities. Each city has its own pair in its site folder (`site/melbourne/new.json`).

## Remote across Australia

Some companies let people work remotely anywhere in Australia, but their postings only name a city (Linktree lists Melbourne and says in the description you can work fully remote). Add `remote across Australia` to the company's notes in `companies.csv` and its Australian roles count, shown as e.g. "Melbourne / Remote". Their Sydney job count then includes all their Australian roles, and the same roles appear on every Australian city's board. Cities in other countries use their own phrase (`remote_note_phrase` in `cities.json`). Check the posting text before adding it: "remote" in a description often means remote for US staff only.
