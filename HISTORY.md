# History

Notes from setting up the tracker: which feeds were checked, which companies were added or left out, and why. Newest first. The README describes how things work now; this file is the record of how they got there.

## December 2026: where the tracker runs

- **GitHub's scheduler was unreliable.** The hourly `schedule:` in `track.yml` started about 5 of 72 expected runs over 1–3 Dec, at random times. A Cloudflare Worker to trigger runs hourly was written (`cloudflare/`) but never deployed.
- **Workday's Cloudflare bot check.** From GitHub's servers, Python's requests to Workday got `429` with `cf-mitigated: challenge` on the first request, while curl from the same server got through. Tests on 5 Dec, all from one home IP, showed it depends on the client's TLS/HTTP fingerprint, not the IP or the request rate:

  | Client | Result |
  | --- | --- |
  | Python on Debian, Ubuntu and Fedora | challenged on the first request |
  | Python on macOS, Homebrew and Alpine | all requests passed |
  | curl on Fedora, Alpine, macOS and Ubuntu | all requests passed |

  So Workday requests now go through curl (`SITES` in `tracker/http.py`), and the Docker image is Alpine-based.
- **A Mac runs it.** The tracker runs hourly in Docker (Colima) on a Mac and pushes its results (`deploy/macos/`). A Linux setup is kept as an alternative (`deploy/fedora/`). GitHub Actions is a manual fallback with no schedule.
- **Multi-city.** Feeds are fetched once and filtered per city (`cities.json`); Sydney kept its files and columns.
- **No Workday companies were removed** at any point: all 13 have been in `companies.csv` since they were added (Telstra on 1 Dec, the rest on 28–29 Nov). Workday was only skipped on GitHub (`SKIP_SYSTEMS`).

## 30 November 2026

### Added

- **Zurich**: SuccessFactors (`www.careers.zurich.com`). zurich.com itself blocks automated visits, but the job site is separate and open.
- **Google (Sydney)**: new `google` module. Google's careers site has no feed, but each results page carries its 20 jobs as data inside the page (the `ds:1` block), which the module reads page by page. Slug is the location to search (`Sydney`, no commas). Includes DeepMind and YouTube roles.
- **Silicon Quantum Computing** (sqc.com): new `careerspage` module, for companies that list roles straight on their own careers page. Slug is the page without https:// (`sqc.com/careers`). The careers page is the list of open roles; each role page's JobPosting data gives the title, date and location, with the page's Organization address used for the city when the posting only says "AU". "General Application" pages are skipped.
- **Workyard**: new `manatal` module for Manatal career pages (`<slug>.careers-page.com`). Slug is the subdomain (`workyard`). It reads the job cards on the careers page, which carry each job's id, title and location. Manatal shows no posting date. Workyard also has an Ashby board, but it held only one older non-design role, so Manatal is tracked.
- **Ecommerce Equation**: not tracked. No careers page and no job board on Greenhouse, Lever, Ashby, Workable, Teamtailor, Breezy, BambooHR or Employment Hero.
- **NSW Government** (iworkfor.nsw.gov.au) is behind a Cloudflare bot check, so it stays untracked.

## 29 November 2026

### Company research, round 2

Added 10 more: Weel, Constantinople, Nearmap, Riot Games, Nine (sitemap module), Envato, Go1, Colonial First State (Oracle), Betashares and Fitness Passport. The last two use Employment Hero's public jobs board rather than its widget, read by a new `ehjobs` module (slug is the part after `employmenthero.com/jobs/organisations/`). HCF was already tracked.

### Company research

Added 26 companies from a research list (see the "Added 29 Nov" block in `companies.csv`), including MYOB, Iress, BJAK, Procreate, REA Group (Workday), ABC (sitemap module), Optus and amaysim (Singtel Group, SuccessFactors) and SafetyCulture (now Mitti, Ashby). Not added: Stake (Breezy), Slyp (HiBob) and Shippit (BambooHR) need new modules; Moroku has no job system.

Requests are now made one at a time per site, and "429 Too Many Requests" responses are retried with a back-off. Workable started rate-limiting after a lot of testing on 29 Nov; it should clear on its own.

## 28 November 2026

### Feed check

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

### Untracked employers

| Group | Employers |
|---|---|
| Added since: Workday | Commonwealth Bank, Zendesk, MECCA, Accenture, Salesforce |
| Added since: systems already supported | Tyro (Teamtailor), SEEK (SmartRecruiters) |
| Added since: own modules | Atlassian (its careers listing), Westpac (Oracle) |
| Added since: more modules | ANZ (SuccessFactors RSS, full list with `rows=`), Macquarie and Woolworths (Avature search pages), Linktree (Gem), LEAP Legal Software (Workable) |
| Readable page, few design roles | Google (results page holds the job data; no Sydney design roles on 28 Nov) |
| Added after a second browser check | NAB (sitemap + JobPosting data; Akamai doesn't block it), IAG (Phenom pages carry job data) |
| Added after a browser check | Zip Co (Greenhouse `zipcolimited`), Suncorp (Oracle), Harrison.ai (Ashby `Harrison.ai`), Employment Hero (its careers widget), Endeavour Group (Attrax sitemap) |
| Hard | Slalom (Phenom, but its server refuses connections from this Mac's built-in Python and curl), TikTok (own system) |
| Blocked | NSW Government (Cloudflare bot check) |
| Unknown | APS Jobs (own job site), NSW Government (blocked by a bot check), Red Energy (careers page 404s) |

### From the LinkedIn check

Added: Mable, Blinq and Coates Group (Lever), Qantas (SmartRecruiters). Not findable: Clove (LinkedIn-only ad), Weel (site blocks automated checks).

Dates differ between company sites and LinkedIn: Coates Group's role went up on its own site 19 Oct but LinkedIn says about 14 Nov, and Mable's has been on its site since April while LinkedIn says 3 weeks. LinkedIn's "posted X ago" seems to reset when an ad is reposted or promoted, so for the [proof step](README.md#proof-step-manual) compare the tracker's `first_seen` with the first time you actually see the role on LinkedIn.
