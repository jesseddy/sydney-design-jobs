# Running autonomously on Fedora Linux

The iMac now runs macOS, so its setup is in [deploy/macos/README.md](../macos/README.md). This guide is for running the same container on a Linux machine instead.

This setup runs the full tracker every hour, for every city in `cities.json` and including the 13 Workday companies. It runs in a small Alpine-based Docker container, started by a Fedora `systemd` timer. Each run commits the updated `data/` and `site/` files and pushes them to GitHub, and every push makes GitHub Pages publish the site.

Why a container, and why Alpine: Workday's Cloudflare bot check challenges Python's own requests from Debian, Ubuntu and Fedora builds on the first request, but lets curl and Alpine's Python through (tested 5 Dec 2026). The tracker sends Workday requests through curl (`SITES` in `tracker/http.py`), and the Alpine image covers everything else.

## 1. Prerequisites on Fedora

Install Docker Engine and the Compose plugin:

```bash
sudo dnf -y install dnf-plugins-core
sudo dnf-3 config-manager --add-repo https://download.docker.com/linux/fedora/docker-ce.repo
sudo dnf -y install docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
# Log out and back in so the docker group takes effect.
```

(Rootless Podman also works: use `podman compose` in place of `docker compose`, change `ExecStart` in the service file to match, and leave `HOST_UID`/`HOST_GID` empty in step 3.)

## 2. Create a repo-scoped SSH deploy key and clone

A deploy key only works for this repository and doesn't expire like a personal access token:

```bash
ssh-keygen -t ed25519 -N "" -C "sydney-design-jobs-linux" -f ~/.ssh/sydney_design_jobs_deploy
cat ~/.ssh/sydney_design_jobs_deploy.pub
```

In GitHub → **Repo Settings → Deploy keys → Add deploy key**, paste the `.pub` key and tick **Allow write access**.

Clone over SSH using that key (a plain `git clone` would use your personal key instead):

```bash
GIT_SSH_COMMAND="ssh -i ~/.ssh/sydney_design_jobs_deploy -o IdentitiesOnly=yes" \
  git clone git@github.com:jesseddy/sydney-design-jobs.git ~/sydney-design-jobs
cd ~/sydney-design-jobs
```

Treat this clone as the machine's own: don't edit files in it. Each run rebases it onto GitHub's `main` before checking feeds, and stops with an alert if that fails. Develop in a separate clone (on this machine or another), and push from there; the runner picks up your changes on its next run.

## 3. Configure and build

```bash
cp deploy/fedora/.env.example deploy/fedora/.env
id -u; id -g                 # put these in HOST_UID / HOST_GID
$EDITOR deploy/fedora/.env   # SSH_KEY_PATH, HOST_UID/HOST_GID, HEALTHCHECK_URL, ALERT_WEBHOOK_URL
```

Every compose command on this machine needs the same three options. **`--env-file` matters:** without it, compose ignores `SSH_KEY_PATH` and blanks `HEALTHCHECK_URL` and `ALERT_WEBHOOK_URL`. Save typing with an alias:

```bash
alias sdj='docker compose --env-file deploy/fedora/.env -f docker-compose.yml -f deploy/fedora/compose.fedora.yml'
sdj build
sdj config | grep -E 'HEALTHCHECK_URL|source:'   # check the URL and key path came through
```

Test before turning on pushing. `-e PUSH=0` runs the tracker without touching git:

```bash
sdj run --rm -e PUSH=0 tracker --dry-run --workday        # all Workday companies should say "ok"
sdj run --rm -e PUSH=0 tracker --dry-run                  # every company, every city
sdj run --rm -e PUSH=0 --entrypoint python3 tracker -m unittest discover -s tests
```

## 4. Install the hourly `systemd` timer

Edit `User=` and `WorkingDirectory=` in `deploy/fedora/sydney-design-jobs.service` to match your Fedora username and path, then install:

```bash
sudo cp deploy/fedora/sydney-design-jobs.service /etc/systemd/system/
sudo cp deploy/fedora/sydney-design-jobs.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now sydney-design-jobs.timer
```

Start one run now and watch it:

```bash
sudo systemctl start sydney-design-jobs.service
journalctl -u sydney-design-jobs.service -f
```

It should end with `Pushed feed update to origin/main.` and `== Done ==`, and a "Job feed update" commit should appear on GitHub, followed by a **Publish site** run. Next scheduled run:

```bash
systemctl list-timers sydney-design-jobs.timer
```

## 5. One automatic writer

`.github/workflows/track.yml` has no schedule (only a manual **Run workflow** button), so there's nothing to turn off. Do turn off the Mac's schedule (`deploy/macos/uninstall.sh`) if you move to Linux: there should be one automatic writer to `main`. `.github/workflows/publish.yml` keeps publishing the site on every push, including this machine's.

## 6. Alerts and staleness monitoring

A machine can't report that it's switched off, so use an outside check as well:

1. Create a free check on [Healthchecks.io](https://healthchecks.io) with **Period: 1 hour** and **Grace Time: 2 hours** (alerts after 3 hours without a successful run). Put its ping URL in `HEALTHCHECK_URL`.
2. Optionally set `ALERT_WEBHOOK_URL` (e.g. a private [ntfy.sh](https://ntfy.sh) topic) for immediate alerts when a feed fails 3 runs in a row, the tracker crashes, or a git fetch/rebase/push fails.

To check how fresh a board is from anywhere:

```bash
python3 -m tracker.healthcheck --url https://jesseddy.github.io/sydney-design-jobs/new.json --max-age-hours 3
```

Each city has its own `new.json` (e.g. `…/melbourne/new.json`).

## 7. Keep the machine awake

```bash
# Disable automatic sleep/suspend
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
```

With a desktop session (GNOME), set **Settings → Power → Screen Blank** to 1–5 minutes and **Automatic Suspend** to Off. Or boot headless with `sudo systemctl set-default multi-user.target` and manage it over SSH.

## Updating the machine

Code changes arrive automatically: each run rebases onto GitHub's `main` before checking feeds. Rebuild the image only when `Dockerfile` or `docker/run.sh` changes:

```bash
cd ~/sydney-design-jobs && sdj build
```

Adding a city needs nothing on the machine. Commit the `cities.json` change and the next run picks it up. If the new city is published somewhere other than `<site>/<city id>`, set `SITE_URL_<ID>` in `deploy/fedora/.env` (e.g. `SITE_URL_MELBOURNE=https://…`).

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Workday companies fail with `HTTP Error 429` and the log mentions `cf-mitigated` | Cloudflare has started challenging curl too. Don't escalate to browser impersonation. Pause Workday with `SKIP_SYSTEMS=workday` in `.env` (saved roles stay up) and look again later. |
| `Permission denied` from git in `~/sydney-design-jobs` on the host | Files written as root by an earlier run. Set `HOST_UID`/`HOST_GID` in `.env`, then once: `sudo chown -R $(id -u):$(id -g) ~/sydney-design-jobs`. |
| Push fails with `Permission denied (publickey)` | Check `SSH_KEY_PATH` (`sdj config`), and that the deploy key has write access. |
| `git rebase failed before run` alert | Someone edited files in the machine's clone. `git status`, then `git stash` or `git reset --hard origin/main`. |
| No Healthchecks pings, but runs succeed | `--env-file` is missing from `ExecStart` or your command. |
