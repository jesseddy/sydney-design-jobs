"""Unit tests for core tracker logic (stdlib unittest, zero external dependencies)."""
from __future__ import annotations

import csv
from email.message import Message
import io
import json
import tempfile
import unittest
import urllib.error
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tracker import cities, feeds, filters, healthcheck, http, sitegen, snapshot
from tracker.__main__ import EMPTY_CLOSE_AFTER, apply_feeds_for_city, just_posted, record_for
from tracker.models import Company, Job
from tracker.sources import atlassian, jobadder, jobadderwidget, rss, sitemap, workday


class TestHttpChallengeAndPacing(unittest.TestCase):
    def test_cf_mitigated_429_fails_fast_without_retries(self):
        calls = 0

        def fake_urlopen(req, timeout=30):
            nonlocal calls
            calls += 1
            hdrs = Message()
            hdrs["Cf-Mitigated"] = "challenge"
            hdrs["Server"] = "cloudflare"
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many Requests",
                hdrs=hdrs,
                fp=io.BytesIO(b"challenge"),
            )

        req = http.urllib.request.Request("https://example.myworkdayjobs.com/test")
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             mock.patch("time.sleep") as mock_sleep:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                http._fetch(req, retries=2, timeout=10)
        self.assertEqual(ctx.exception.code, 429)
        self.assertEqual(calls, 1)
        mock_sleep.assert_not_called()

    def test_shared_sites_includes_workday_and_workable(self):
        self.assertEqual(http._site_key("cba.wd3.myworkdayjobs.com"), "myworkdayjobs.com")
        self.assertEqual(http._site_key("apply.workable.com"), "apply.workable.com")


class TestCurlTransport(unittest.TestCase):
    def test_parse_headers_uses_last_response_after_redirect(self):
        text = ("HTTP/1.1 301 Moved Permanently\r\nLocation: /x\r\n\r\n"
                "HTTP/2 429\r\ncf-mitigated: challenge\r\nServer: cloudflare\r\n\r\n")
        code, reason, headers = http._parse_curl_headers(text)
        self.assertEqual(code, 429)
        self.assertEqual(headers.get("Cf-Mitigated"), "challenge")

    def _fake_run(self, header_text: str, body: bytes, seen: list):
        def run(cmd, input=None, capture_output=True, timeout=None):
            seen.append((cmd, input))
            with open(cmd[cmd.index("--dump-header") + 1], "w") as f:
                f.write(header_text)
            return mock.Mock(returncode=0, stdout=body, stderr=b"")
        return run

    def test_post_sends_headers_and_body_and_returns_body(self):
        seen = []
        req = http.urllib.request.Request("https://x.wd3.myworkdayjobs.com/jobs", data=b'{"a":1}',
                                          headers={"User-Agent": http.USER_AGENT, "Content-Type": "application/json"})
        with mock.patch("subprocess.run", side_effect=self._fake_run("HTTP/2 200\r\n\r\n", b"{}", seen)):
            self.assertEqual(http._curl_open(req, timeout=10), b"{}")
        cmd, sent = seen[0]
        self.assertEqual(cmd[cmd.index("--request") + 1], "POST")
        self.assertIn(f"User-agent: {http.USER_AGENT}", cmd)
        self.assertEqual(sent, b'{"a":1}')

    def test_challenge_raises_http_error_that_fails_fast(self):
        seen = []
        req = http.urllib.request.Request("https://x.wd3.myworkdayjobs.com/jobs")
        run = self._fake_run("HTTP/2 429\r\ncf-mitigated: challenge\r\n\r\n", b"<html>", seen)
        with mock.patch("subprocess.run", side_effect=run), mock.patch("time.sleep") as sleep:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                http._fetch(req, retries=2, timeout=10, via_curl=True)
        self.assertEqual(ctx.exception.code, 429)
        self.assertEqual(len(seen), 1)
        sleep.assert_not_called()

    def test_get_routes_only_workday_through_curl(self):
        with mock.patch.object(http, "_curl_open", return_value=b"curl") as c, \
             mock.patch.object(http, "_urlopen", return_value=b"urllib") as u, \
             mock.patch.object(http, "_pace"):
            self.assertEqual(http.get("https://cba.wd3.myworkdayjobs.com/wday/cxs/x"), b"curl")
            self.assertEqual(http.get("https://boards-api.greenhouse.io/v1/boards/x/jobs"), b"urllib")
        self.assertEqual((c.call_count, u.call_count), (1, 1))


class TestWorkdayDetailCaching(unittest.TestCase):
    def test_reuses_saved_open_design_role_without_detail_fetch(self):
        listing = {
            "total": 2,
            "facets": [{"facetParameter": "locationCountry", "values": [{"id": workday.AUSTRALIA_ID}]}],
            "jobPostings": [
                {
                    "title": "Senior Product Designer",
                    "externalPath": "/job/Sydney/Senior-Product-Designer_1",
                    "locationsText": "2 Locations",
                },
                {
                    "title": "Lead UX Designer",
                    "externalPath": "/job/Sydney/Lead-UX-Designer_2",
                    "locationsText": "Sydney, NSW",
                },
            ],
        }
        detail_calls = []

        def fake_post(url, body):
            return listing

        def fake_get(url):
            detail_calls.append(url)
            return {
                "jobPostingInfo": {
                    "location": "Sydney, NSW",
                    "additionalLocations": [],
                    "country": {"descriptor": "Australia"},
                    "remoteType": "Hybrid",
                    "startDate": "2026-12-04",
                    "externalUrl": "https://example.wd3.myworkdayjobs.com/site/job/2",
                }
            }

        known = {
            "/job/Sydney/Senior-Product-Designer_1": {
                "id": "workday:example.wd3.myworkdayjobs.com/site:/job/Sydney/Senior-Product-Designer_1",
                "location": "Sydney, NSW; Melbourne, VIC",
                "posted_at": "2026-11-28",
                "closed_at": None,
                "url": "https://example.wd3.myworkdayjobs.com/site/job/1",
            }
        }
        with mock.patch.object(workday, "post_json", side_effect=fake_post), \
             mock.patch.object(workday, "get_json", side_effect=fake_get):
            jobs = workday.fetch("example.wd3.myworkdayjobs.com/site", known=known)

        self.assertEqual(len(jobs), 2)
        # Only the unseen role should have triggered a detail GET
        self.assertEqual(len(detail_calls), 1)
        self.assertIn("Lead-UX-Designer_2", detail_calls[0])
        cached = jobs[0]
        self.assertEqual(cached.locations, ["Sydney, NSW", "Melbourne, VIC"])
        self.assertEqual(cached.posted_at, "2026-11-28")
        self.assertTrue(filters.matches(cached))


class TestSnapshotPreservesSkipped(unittest.TestCase):
    def test_skipped_system_keeps_existing_ok_row_for_today(self):
        with tempfile.TemporaryDirectory() as tmp:
            daily = Path(tmp) / "daily.csv"
            daily_cos = Path(tmp) / "daily_companies.csv"
            with daily_cos.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=snapshot.COMPANY_FIELDS)
                w.writeheader()
                w.writerow({
                    "date": "2026-12-05",
                    "company": "Commonwealth Bank",
                    "status": "ok",
                    "all_sydney_roles": 70,
                    "all_sydney_roles_is_minimum": "yes",
                    "open_design_roles": 2,
                })

            cba = Company("Commonwealth Bank", "Bank", "https://example.com", "workday", "cba.wd3.myworkdayjobs.com/CommBank_Careers")
            canva = Company("Canva", "SaaS", "https://example.com", "smartrecruiters", "canva")
            db = {"companies": {}, "jobs": []}
            status = {
                canva.key: {"name": "Canva", "consecutive_failures": 0, "sydney_jobs": 10, "sydney_jobs_min": False, "design_jobs": 1},
            }
            with mock.patch.object(snapshot, "DAILY", daily), \
                 mock.patch.object(snapshot, "DAILY_COMPANIES", daily_cos):
                snapshot.record([cba, canva], db, status, set(), "2026-12-05T03:00:00Z", skipped_keys={cba.key})

            rows = {r["company"]: r for r in snapshot.read_rows(daily_cos)}
            self.assertEqual(rows["Commonwealth Bank"]["status"], "ok")
            self.assertEqual(rows["Commonwealth Bank"]["all_sydney_roles"], "70")
            self.assertEqual(rows["Canva"]["all_sydney_roles"], "10")
            daily_rows = snapshot.read_rows(daily)
            self.assertEqual(daily_rows[0]["all_sydney_roles"], "80")
            self.assertEqual(daily_rows[0]["companies_paused"], "0")


class TestLeaveOutOfShare(unittest.TestCase):
    def test_marked_company_is_tracked_but_not_in_share(self):
        with tempfile.TemporaryDirectory() as tmp:
            daily, daily_cos = Path(tmp) / "daily.csv", Path(tmp) / "daily_companies.csv"
            gyg = Company("GYG", "Food", "https://example.com", "smartrecruiters", "gyg", "Mostly restaurants; leave out of share")
            canva = Company("Canva", "SaaS", "https://example.com", "smartrecruiters", "canva")
            status = {
                gyg.key: {"consecutive_failures": 0, "sydney_jobs": 300, "sydney_jobs_min": False, "design_jobs": 1},
                canva.key: {"consecutive_failures": 0, "sydney_jobs": 20, "sydney_jobs_min": False, "design_jobs": 1},
            }
            with mock.patch.object(snapshot, "DAILY", daily), mock.patch.object(snapshot, "DAILY_COMPANIES", daily_cos):
                snapshot.record([gyg, canva], {"companies": {}, "jobs": []}, status, set(), "2026-12-05T03:00:00Z")
            row, = snapshot.read_rows(daily)
            self.assertEqual((row["all_sydney_roles"], row["design_share_of_sydney_pct"], row["companies_tracked"]), ("20", "5.0", "2"))
            self.assertEqual({r["company"]: r["all_sydney_roles"] for r in snapshot.read_rows(daily_cos)}, {"GYG": "300", "Canva": "20"})


class TestHealthcheckAndFeeds(unittest.TestCase):
    def test_healthcheck_fresh_and_stale(self):
        now = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)
        ok, _ = healthcheck.check_freshness((now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), 3.0, now=now)
        self.assertTrue(ok)
        ok, _ = healthcheck.check_freshness((now - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ"), 3.0, now=now)
        self.assertFalse(ok)

    def test_feeds_when_parses_z_and_offset(self):
        self.assertEqual(feeds._when("2026-12-05T01:52:06Z"), datetime(2026, 12, 5, 1, 52, 6, tzinfo=timezone.utc))
        self.assertEqual(feeds._when("2026-12-05T01:52:06+00:00"), datetime(2026, 12, 5, 1, 52, 6, tzinfo=timezone.utc))


class TestMultiCity(unittest.TestCase):
    def _make_cities(self, root: Path):
        cfg = {
            "default": "sydney",
            "cities": [
                json.loads((cities.CITIES_JSON).read_text())["cities"][0],
                {
                    "id": "melbourne",
                    "name": "Melbourne",
                    "title": "Melbourne Product Design Jobs",
                    "country": "Australia",
                    "country_codes": ["au", "aus", "australia"],
                    "country_pattern": r"\b(australia|aus|au|anz)\b",
                    "country_states_pattern": r"\b(nsw|vic|victoria|qld|queensland|tas|tasmania)\b",
                    "city_pattern": r"\b(melbourne|vic|victoria)\b",
                    "country_level_pattern": r"\b(australia|aus|au|anz|multiple\s+locations|various|nationwide)\b",
                    "remote_note_phrase": "remote across australia",
                    "remote_label": "Remote, Australia",
                    "timezone": "Australia/Melbourne",
                    "locale": "en-AU",
                    "rss_language": "en-au",
                    "site_url": "https://example.com/melbourne",
                    "data_dir": "data/melbourne",
                    "site_dir": "site/melbourne",
                },
                {
                    "id": "london",
                    "name": "London",
                    "title": "London Product Design Jobs",
                    "country": "United Kingdom",
                    "country_codes": ["gb", "uk", "united kingdom"],
                    "country_pattern": r"\b(united\s+kingdom|uk|gb|britain)\b",
                    "city_pattern": r"\blondon\b",
                    "country_level_pattern": r"\b(united\s+kingdom|uk|gb|nationwide)\b",
                    "remote_note_phrase": "remote across uk",
                    "remote_label": "Remote, UK",
                    "timezone": "Europe/London",
                    "locale": "en-GB",
                    "rss_language": "en-gb",
                    "site_url": "https://example.com/london",
                    "data_dir": "data/london",
                    "site_dir": "site/london",
                },
            ],
        }
        cfg_path = root / "cities.json"
        cfg_path.write_text(json.dumps(cfg))
        loaded, default_id = cities.load_cities(cfg_path, root=root)
        return {c.id: c for c in loaded}, default_id

    def test_single_fetch_filters_into_multiple_cities_without_leaking_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            city_map, default_id = self._make_cities(root)
            self.assertEqual(default_id, "sydney")

            # Minimal template HTML so sitegen can render melbourne/index.html
            (root / "site").mkdir(parents=True)
            template = root / "site" / "index.html"
            template.write_text(
                '<title>Sydney Product Design Jobs</title>'
                '<link rel="icon" href="images/mark.svg">'
                '<h1>Sydney product design jobs</h1>'
            )

            stripe = Company("Stripe", "Fintech", "https://stripe.com/careers", "greenhouse", "stripe")
            linktree = Company("Linktree", "Consumer", "https://jobs.gem.com/linktree", "gem", "linktree", "remote across Australia")
            google_syd = Company("Google (Sydney)", "Big tech", "https://careers.google.com", "google", "Sydney", "cities: sydney")

            self.assertTrue(google_syd.applies_to(city_map["sydney"]))
            self.assertFalse(google_syd.applies_to(city_map["melbourne"]))
            self.assertTrue(stripe.applies_to(city_map["london"]))

            fetched = {
                stripe.key: [
                    Job("1", "Product Designer", "https://stripe.com/1", ["Sydney, Australia"], country="Australia", posted_at="2026-12-04"),
                    Job("2", "Senior Product Designer", "https://stripe.com/2", ["Melbourne, Australia"], country="Australia", posted_at="2026-12-04"),
                    Job("3", "Staff Product Designer", "https://stripe.com/3", ["London, UK"], country="GB", posted_at="2026-12-04"),
                    Job("4", "Software Engineer", "https://stripe.com/4", ["Melbourne, Australia"], country="Australia"),
                ],
                linktree.key: [
                    Job("10", "Product Designer", "https://gem.com/10", ["Melbourne, Australia"], country="Australia", posted_at="2026-12-04"),
                ],
                google_syd.key: [
                    Job("20", "UX Researcher", "https://google.com/20", ["Sydney, NSW, Australia"], country="Australia", posted_at="2026-12-04"),
                ],
            }
            all_companies = [stripe, linktree, google_syd]
            seen_at = "2026-12-05T03:00:00Z"

            with mock.patch.object(sitegen, "TEMPLATE", template):
                for cid in ("sydney", "melbourne", "london"):
                    city = city_map[cid]
                    db = {"companies": {}, "jobs": []}
                    status = {}
                    broken = apply_feeds_for_city(
                        city, all_companies, all_companies, fetched, {}, db, status, seen_at,
                        paused_keys=set(), skipped_keys=set(),
                    )
                    self.assertEqual(broken, [])

            # Sydney: Stripe(1) + Linktree(10, remote across AU) + Google(20) = 3 open roles
            syd_db = json.loads(city_map["sydney"].jobs_json.read_text())
            self.assertEqual(len(syd_db["jobs"]), 3)

            # Melbourne: Stripe(2) + Linktree(10) = 2 open roles (Google Sydney excluded by cities: sydney)
            mel_db = json.loads(city_map["melbourne"].jobs_json.read_text())
            self.assertEqual(len(mel_db["jobs"]), 2)
            mel_daily = snapshot.read_rows(city_map["melbourne"].daily_csv)
            self.assertEqual(mel_daily[0]["all_city_roles"], "3")  # Stripe 2 + Linktree 1
            mel_html = (city_map["melbourne"].site_dir / "index.html").read_text()
            self.assertIn("<title>Melbourne Product Design Jobs</title>", mel_html)
            self.assertIn('href="../images/mark.svg"', mel_html)

            # London: Stripe(3) only; Linktree's AU job wasn't mutated with Remote, UK
            lon_db = json.loads(city_map["london"].jobs_json.read_text())
            self.assertEqual([j["title"] for j in lon_db["jobs"]], ["Staff Product Designer"])
            lon_rss = (city_map["london"].site_dir / "feed.xml").read_text()
            self.assertIn("<language>en-gb</language>", lon_rss)
            self.assertIn("London Product Design Jobs", lon_rss)

    def test_empty_feed_closes_roles_after_two_consecutive_empty_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            city_map, _ = self._make_cities(root)
            syd = city_map["sydney"]
            comp = Company("SmallCo", "SaaS", "https://example.com", "lever", "smallco")
            db = {
                "companies": {comp.key: {"name": comp.name, "first_checked": "2026-12-01T00:00:00Z"}},
                "jobs": [record_for(comp, Job("1", "Product Designer", "https://example.com/1", ["Sydney"]), "2026-12-01T00:00:00Z", False)],
            }
            status = {}

            # 1st empty run: role stays open (protects against API hiccup)
            apply_feeds_for_city(
                syd, [comp], [comp], {comp.key: []}, {}, db, status, "2026-12-05T01:00:00Z",
                paused_keys=set(), skipped_keys=set(), dry_run=True,
            )
            self.assertIsNone(db["jobs"][0]["closed_at"])
            self.assertEqual(status[comp.key]["consecutive_empty"], 1)

            # 2nd consecutive empty run: role closes
            apply_feeds_for_city(
                syd, [comp], [comp], {comp.key: []}, {}, db, status, "2026-12-05T02:00:00Z",
                paused_keys=set(), skipped_keys=set(), dry_run=True,
            )
            self.assertEqual(db["jobs"][0]["closed_at"], "2026-12-05T02:00:00Z")
            self.assertEqual(EMPTY_CLOSE_AFTER, 2)

    def _run_twice(self, before, after, later):
        """Run one company's feed twice; returns the saved roles."""
        with tempfile.TemporaryDirectory() as tmp:
            city_map, _ = self._make_cities(Path(tmp))
            comp = Company("SmallCo", "SaaS", "https://example.com", "lever", "smallco")
            db = {"companies": {comp.key: {"name": comp.name, "first_checked": "2026-12-01T00:00:00Z"}}, "jobs": []}
            other = Job("99", "UX Researcher", "https://example.com/99", ["Sydney"])
            for feed, at in ((before, "2026-12-02T00:00:00Z"), ([other], "2026-12-03T00:00:00Z"), ([other, *after], later)):
                apply_feeds_for_city(city_map["sydney"], [comp], [comp], {comp.key: feed}, {}, db, {}, at,
                                     paused_keys=set(), skipped_keys=set(), dry_run=True)
            return [j for j in db["jobs"] if j["title"] == "Product Designer"]

    def test_relisted_role_keeps_its_dates(self):
        old = Job("1", "Product Designer", "https://example.com/1", ["Sydney"], posted_at="2026-12-02")
        new = Job("2", "Product Designer", "https://example.com/2", ["Sydney"], posted_at="2026-12-05")
        rec, = self._run_twice([old], [new], "2026-12-05T00:00:00Z")
        self.assertEqual((rec["first_seen"], rec["posted_at"], rec["closed_at"]), ("2026-12-02T00:00:00Z", "2026-12-02", None))
        self.assertEqual((rec["id"], rec["first_id"], rec["url"]), ("lever:smallco:2", "lever:smallco:1", "https://example.com/2"))

    def test_long_gone_or_second_opening_is_a_new_role(self):
        old = Job("1", "Product Designer", "https://example.com/1", ["Sydney"])
        new = Job("2", "Product Designer", "https://example.com/2", ["Sydney"])
        self.assertEqual(len(self._run_twice([old], [new], "2026-12-20T00:00:00Z")), 2)  # gone 17 days
        self.assertEqual(len(self._run_twice([old], [old, new], "2026-12-05T00:00:00Z")), 2)  # both up at once

    def test_sitemap_country_inference(self):
        self.assertEqual(sitemap._host_country("careers.nab.com.au"), "Australia")
        self.assertEqual(sitemap._host_country("careers.example.co.uk"), "United Kingdom")
        self.assertEqual(sitemap._host_country("careers.example.com"), "")
        self.assertEqual(sitemap._country({"jobLocation": {"address": {"addressCountry": "GB"}}}), "GB")
        self.assertEqual(sitemap._country({"jobLocation": {"address": {"addressCountry": "AU"}}}), "Australia")


class TestReviewFixes(unittest.TestCase):
    def _melbourne_under_default_site(self, site_url=""):
        syd = cities.default_city()
        return replace(syd, id="melbourne", name="Melbourne", title="Melbourne Product Design Jobs",
                       site_url=site_url, site_dir=syd.site_dir / "melbourne", count_field_prefix="city")

    def test_city_without_site_url_is_published_under_default_site(self):
        mel = self._melbourne_under_default_site()
        with mock.patch.dict("os.environ", {"SITE_URL": "https://jobs.example.com"}):
            self.assertEqual(feeds.site_url_for(mel), "https://jobs.example.com/melbourne")
            self.assertEqual(feeds.site_url_for(self._melbourne_under_default_site("https://mel.example.com/")),
                             "https://mel.example.com")

    def test_city_page_keeps_shared_images_at_root_url(self):
        base = "https://jobs.example.com/"
        html = (f'<link rel="canonical" href="{base}">'
                f'<meta property="og:image" content="{base}images/og.png">'
                '<title>Sydney Product Design Jobs</title><img src="images/mark.svg">')
        with mock.patch.dict("os.environ", {"SITE_URL": base}):
            out = sitegen.render_city_html(html, self._melbourne_under_default_site(), asset_prefix="../")
        self.assertIn(f'href="{base}melbourne/"', out)
        self.assertIn(f'content="{base}images/og.png"', out)
        self.assertIn('src="../images/mark.svg"', out)
        self.assertIn("<title>Melbourne Product Design Jobs</title>", out)

    def test_workday_reopens_cached_role_whose_listed_location_changed(self):
        listing = {"total": 1, "facets": [{"facetParameter": "c", "values": [{"id": workday.AUSTRALIA_ID}]}],
                   "jobPostings": [{"title": "Product Designer", "externalPath": "/job/1", "locationsText": "Melbourne, VIC"}]}
        known = {"/job/1": {"location": "Sydney, NSW", "posted_at": "2026-11-28", "closed_at": None}}
        detail = {"jobPostingInfo": {"location": "Melbourne, VIC", "startDate": "2026-11-28"}}
        with mock.patch.object(workday, "post_json", return_value=listing), \
             mock.patch.object(workday, "get_json", return_value=detail) as get:
            jobs = workday.fetch("x.wd3.myworkdayjobs.com/site", known=known)
        self.assertEqual(get.call_count, 1)
        self.assertEqual(jobs[0].locations, ["Melbourne, VIC"])
        self.assertFalse(filters.matches(jobs[0]))  # no longer a Sydney role

    def test_country_field_can_list_several_countries(self):
        job = Job("1", "Product Designer", "u", ["Australia"], country="Singapore; Australia")
        self.assertTrue(filters.in_country(job, cities.default_city()))
        self.assertTrue(filters.matches(job))

    def test_curl_sites_use_suffix_matching(self):
        self.assertTrue(http.CURL_SITES <= set(http.SITES))
        self.assertIn(http._site_key("acme.wd5.myworkdayjobs.com"), http.CURL_SITES)
        self.assertNotIn(http._site_key("boards-api.greenhouse.io"), http.CURL_SITES)


class TestJobAdderSource(unittest.TestCase):
    FEED = {
        "Fields": {"Field": [
            {"@attributes": {"name": "Category"}, "Values": {"Value": [{"@attributes": {"name": "Accounting"}}]}},
            {"@attributes": {"name": "Location"}, "Values": {"Value": [
                {"@attributes": {"name": "Sydney"}}, {"@attributes": {"name": "Melbourne"}}]}},
        ]},
        "Job": [
            {"@attributes": {"jid": "1137142", "datePosted": "2026-12-07"},
             "Title": "Lead Product Designer (Contract)",
             "Classifications": {"Classification": ["Accounting", "Accountant - Chartered / CPA", "Sydney", "Contract or Temp"]},
             "Apply": {"Url": "https://apply.jobadder.com/18231/1137142/abc"}},
            {"@attributes": {"jid": "1136553"}, "Title": "L&D Specialist",
             "Classifications": {"Classification": ["Accounting", "Sydney / Melbourne"]},
             "Apply": {"Url": "https://apply.jobadder.com/18231/1136553/abc"}},
            {"@attributes": {"jid": "1"}, "Title": "No link, skipped"},
        ],
    }

    def test_parses_jobs_and_places(self):
        jobs = jobadder.parse(self.FEED)
        self.assertEqual([j.id for j in jobs], ["1137142", "1136553"])
        self.assertEqual(jobs[0].locations, ["Sydney"])  # category names aren't places
        self.assertEqual(jobs[0].posted_at, "2026-12-07")
        self.assertEqual(jobs[1].locations, ["Sydney", "Melbourne"])
        self.assertTrue(filters.matches(jobs[0]))

    def test_single_job_not_in_a_list(self):
        feed = dict(self.FEED, Job=self.FEED["Job"][0])
        self.assertEqual(len(jobadder.parse(feed)), 1)


class TestJustPosted(unittest.TestCase):
    """On a company's first check, roles it posted in the last 2 days still count as new."""

    def job(self, posted_at):
        return Job(id="1", title="Product Designer", url="https://example.com/1", posted_at=posted_at)

    def test_recent_posting_counts_as_new(self):
        self.assertTrue(just_posted(self.job("2026-12-07"), "2026-12-08T04:00:22Z"))
        self.assertTrue(just_posted(self.job("2026-12-06T09:00:00Z"), "2026-12-08T04:00:22Z"))

    def test_older_or_undated_posting_is_seeded(self):
        self.assertFalse(just_posted(self.job("2026-12-05"), "2026-12-08T04:00:22Z"))
        self.assertFalse(just_posted(self.job(None), "2026-12-08T04:00:22Z"))


class TestJobAdderWidgetSource(unittest.TestCase):
    HTML = """ <div class="ja-job-list-container"> <div class="ja-job-list">
      <div class="job"> <h2 class="title"> <a data-job-id="940261" href="#" title="Senior Product Designer">Senior Product Designer</a> </h2>
        <div class="meta"> <ul class="classifications"> <li data-id="1"> Banking &amp; Finance </li> <li data-id="2"> Mortgages / Lending </li>
        <li data-id="3"> Sydney / Melbourne </li> <li data-id="4"> Permanent / Full Time </li> </ul>
        <p class="date-posted"> 4/12/2026 </p> </div> </div>
      <div class="job"> <h2 class="title"> <a href="#">No id, skipped</a> </h2> </div>
    </div> </div>"""

    def test_parses_jobs(self):
        jobs = jobadderwidget.parse(self.HTML, "https://www.example.com.au/careers")
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.id, "940261")
        self.assertEqual(job.title, "Senior Product Designer")
        self.assertEqual(job.url, "https://www.example.com.au/careers?ja-job=940261")
        self.assertEqual(job.locations, ["Sydney", "Melbourne"])  # "Mortgages / Lending" isn't a place
        self.assertEqual(job.posted_at, "2026-12-04")
        self.assertTrue(filters.matches(job))

    def test_office_names_count_as_places(self):
        self.assertEqual(jobadderwidget._places(["Insurance", "Sydney Office", "Brisbane Office"]), ["Sydney", "Brisbane"])

    def test_unwraps_jsonp(self):
        self.assertEqual(jobadderwidget._unwrap('cb(" \\u003cdiv\\u003e");'), " <div>")


class TestAtlassianSource(unittest.TestCase):
    def page(self, rows):
        block = {"type": "json", "value": rows}
        return '<script>[{"type":"careersGallery","parameters":{"data":' + json.dumps(block, separators=(",", ":")) + "}}]</script>"

    def test_reads_jobs_from_page_data(self):
        row = {"fields": {"id": "28236", "title": "Design Lead ",
                          "locations": ["Sydney - Australia -   Sydney,  2000 Australia", "Remote - Remote"]}}
        job, = atlassian.parse(self.page([row]))
        self.assertEqual((job.id, job.title), ("28236", "Design Lead"))
        self.assertEqual(job.locations, ["Sydney - Australia", "Remote - Remote"])
        self.assertEqual(job.url, "https://www.atlassian.com/company/careers/details/28236")

    def test_empty_or_missing_list_fails_rather_than_closing_roles(self):
        for page in (self.page([]), "<html></html>"):
            with self.assertRaises(ValueError):
                atlassian.parse(page)


if __name__ == "__main__":
    unittest.main()


class TestRssSource(unittest.TestCase):
    FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Jobs</title>
  <item>
    <title><![CDATA[Senior Product Designer &amp; Researcher]]></title>
    <link>https://careers.example.com.au/job-details/query/Senior+Product+Designer/in/Sydney/9856480/</link>
    <guid>https://careers.example.com.au/job-details/query/x/in/Australia+-+NSW/9856480/</guid>
    <pubDate>Fri, 04 Dec 2026</pubDate>
    <category><![CDATA[Australia - NSW/Sydney]]></category>
    <category><![CDATA[Design &amp; Architecture/Other]]></category>
  </item>
  <item>
    <title>No link, skipped</title>
  </item>
</channel></rss>"""

    def test_parses_adlogic_items(self):
        jobs = rss.parse(self.FEED)
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.id, "9856480")
        self.assertEqual(job.title, "Senior Product Designer & Researcher")
        self.assertEqual(job.locations, ["Sydney, NSW, Australia"])  # department category ignored
        self.assertEqual(job.posted_at, "2026-12-04")
        self.assertTrue(filters.matches(job))

    def test_dates_with_and_without_time(self):
        self.assertEqual(rss._date("Fri, 04 Dec 2026 09:30:00 +1100"), "2026-12-04")
        self.assertEqual(rss._date("Fri, 04 Dec 2026"), "2026-12-04")
        self.assertIsNone(rss._date("someday"))
