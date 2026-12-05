# Running autonomously on macOS (iMac with Colima)

This runs the full tracker every hour, for every city and including Workday, in the same Alpine-based Docker container used on Linux. [Colima](https://github.com/abiosoft/colima) provides Docker on the Mac (a small Linux VM, free, no Docker Desktop licence). A launchd job starts the container at :17 past each hour. Each run pulls `main`, checks the feeds, commits the results and pushes them to GitHub, and every push makes GitHub Pages publish the site.

Tested on macOS Sequoia, Intel (including OpenCore Legacy Patcher Macs) and Apple Silicon. It suits an always-on Mac or a laptop that sleeps; for a laptop, read [Running on a laptop that sleeps](#running-on-a-laptop-that-sleeps) before step 1.

## 1. Mac settings for an always-on machine

The schedule and Colima run inside your user session, so the Mac must be logged in and awake.

- **Log in automatically:** System Settings → Users & Groups → **Automatically log in as** → your user. macOS only offers this with FileVault off (System Settings → Privacy & Security → FileVault).
- **Don't sleep:**
  ```bash
  sudo pmset -a sleep 0 disksleep 0 displaysleep 10   # never sleep; the display may turn off
  sudo pmset -a autorestart 1                         # start up again after a power cut
  pmset -g | grep -E ' sleep|autorestart'             # check
  ```
- **Updates:** OpenCore Legacy Patcher may need to re-apply its root patches after a macOS update. In System Settings → General → Software Update → Automatic Updates, turn off **Install macOS updates** and install them by hand when you can check the Mac afterwards. Security responses and system data files can stay on.

## 2. Install Homebrew, Colima and Docker

```bash
# Homebrew (https://brew.sh); on an Intel Mac it installs to /usr/local
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

brew install colima docker docker-compose docker-buildx

# Let the docker command find the compose and buildx plugins
mkdir -p ~/.docker/cli-plugins
ln -sfn "$(brew --prefix)/opt/docker-compose/bin/docker-compose" ~/.docker/cli-plugins/docker-compose
ln -sfn "$(brew --prefix)/opt/docker-buildx/bin/docker-buildx" ~/.docker/cli-plugins/docker-buildx

# Create the VM once with these settings (they're saved for later starts)
colima start --vm-type vz --mount-type virtiofs --cpu 2 --memory 2 --disk 20

# Start Colima at every login
colima stop
brew services start colima

docker run --rm hello-world   # check Docker works
```

Colima shares your home folder with the VM, so keep the repo somewhere under `~`.

## 3. Create a repo-scoped SSH deploy key and clone

A deploy key only works for this repository and doesn't expire like a personal access token:

```bash
ssh-keygen -t ed25519 -N "" -C "sydney-design-jobs-imac" -f ~/.ssh/sydney_design_jobs_deploy
cat ~/.ssh/sydney_design_jobs_deploy.pub
```

In GitHub → **Repo Settings → Deploy keys → Add deploy key**, paste the `.pub` key and tick **Allow write access**.

Clone over SSH using that key (a plain `git clone` would use your personal key instead):

```bash
GIT_SSH_COMMAND="ssh -i ~/.ssh/sydney_design_jobs_deploy -o IdentitiesOnly=yes" \
  git clone git@github.com:jesseddy/sydney-design-jobs.git ~/sydney-design-jobs
cd ~/sydney-design-jobs
```

**This clone is the runner's, not yours.** Don't edit files in it. Each run rebases it onto GitHub's `main` before checking feeds, and stops with an alert if that fails.

If you also develop on this Mac, keep two separate clones:

| Clone | Used for | How it gets changes |
| --- | --- | --- |
| `~/sydney-design-jobs` (above) | The hourly runner only | Pulls `main` at the start of every run; pushes the feed results |
| e.g. `~/Developer/sydney-design-jobs` | Your edits | You commit and push as usual, and `git pull` to fetch the runner's hourly commits |

Don't point the runner at your development clone. A run would rebase onto `main` underneath your work in progress, and would commit or fail on your uncommitted changes. Your pushed changes reach the runner on its next run.

## 4. Configure and test

```bash
cp deploy/macos/.env.example deploy/macos/.env
open -e deploy/macos/.env    # set SSH_KEY_PATH (full path), HEALTHCHECK_URL, ALERT_WEBHOOK_URL
```

`deploy/macos/run-hourly.sh` is what launchd runs. It starts Colima if needed, then runs the container with the right compose files and `--env-file`. With `PUSH=0` in front it runs the tracker without touching git, and extra arguments go to the tracker:

```bash
PUSH=0 deploy/macos/run-hourly.sh --dry-run --workday   # builds the image the first time; all Workday companies should say "ok"
PUSH=0 deploy/macos/run-hourly.sh --dry-run             # every company, every city
docker compose run --rm --entrypoint python3 tracker -m unittest discover -s tests
```

Check the settings came through (the health check URL and key path should be filled in):

```bash
docker compose --env-file deploy/macos/.env -f docker-compose.yml -f deploy/macos/compose.macos.yml config | grep -E 'HEALTHCHECK_URL|source:'
```

Then one real run, which commits and pushes:

```bash
deploy/macos/run-hourly.sh
```

It should end with `Pushed feed update to origin/main.` (or `No data changes to commit.`) and `== Done ==`. A "Job feed update" commit and a **Publish site** run should appear on GitHub.

## 5. Install the hourly schedule

```bash
deploy/macos/install.sh
```

This also removes the older schedule from `schedule/install.sh` (which ran Python directly), so only one schedule pushes. To check on it:

```bash
launchctl kickstart gui/$(id -u)/com.sydneydesignjobs.docker   # run now
tail -f ~/Library/Logs/sydney-design-jobs.log                  # watch
launchctl print gui/$(id -u)/com.sydneydesignjobs.docker | grep -E 'state|last exit'
```

`deploy/macos/uninstall.sh` stops it. If the Mac is asleep at :17, launchd runs the job once when it wakes.

## Running on a laptop that sleeps

This works without intervention, with gaps while the lid is closed:

- **Catching up on wake.** If the Mac is asleep at :17, launchd runs the job once when it wakes. Several missed hours become one run, not one per hour. That run checks everything, so nothing is lost; roles that went up meanwhile just get a later `first_seen` time.
- **Wi-Fi and clock.** `run-hourly.sh` waits up to 2 minutes for a connection to GitHub, and corrects the Colima VM's clock if it's behind the Mac's (the tracker stamps roles with that clock).
- **Colima** pauses with the Mac and carries on after waking. After a restart, the login service starts it again, or `run-hourly.sh` does.
- **Logged out or shut down:** nothing runs until you log in.
- **Mid-run sleep:** the run finishes after waking. If the push fails, the next run pushes both commits.

What to change on a laptop:

- Skip step 1's `pmset` and automatic login settings.
- In Healthchecks.io, make the grace time longer than the laptop usually sleeps (e.g. 12 hours), or leave `HEALTHCHECK_URL` empty. Otherwise you'll be alerted every night.
- Don't schedule a laptop while another machine or GitHub Actions also runs the tracker hourly. Each writer commits the same generated files, so their pushes conflict, and the second one stops with a "rebase failed" or "pull --rebase conflict" alert. As a backup, leave it unscheduled and run `deploy/macos/run-hourly.sh` by hand when the main runner is down.

## 6. GitHub Actions

Nothing to do: `.github/workflows/track.yml` has no schedule, so the Mac is the only automatic writer to `main`. The workflow's **Run workflow** button is a manual fallback for when the Mac is off for a long time. `.github/workflows/publish.yml` publishes the site on every push, including the Mac's.

## 7. Alerts and staleness monitoring

A machine can't report that it's switched off, so use an outside check as well:

1. Create a free check on [Healthchecks.io](https://healthchecks.io) with **Period: 1 hour** and **Grace Time: 2 hours** (alerts after 3 hours without a successful run). Put its ping URL in `HEALTHCHECK_URL`.
2. Optionally set `ALERT_WEBHOOK_URL` (e.g. a private [ntfy.sh](https://ntfy.sh) topic) for immediate alerts when a feed fails 3 runs in a row, the tracker crashes, or a git fetch/rebase/push fails.

To check how fresh a board is from anywhere:

```bash
python3 -m tracker.healthcheck --url https://jesseddy.github.io/sydney-design-jobs/new.json --max-age-hours 3
```

## Updating the Mac

Code changes arrive automatically: each run rebases onto GitHub's `main` before checking feeds. Rebuild the image only when `Dockerfile` or `docker/run.sh` changes:

```bash
cd ~/sydney-design-jobs && docker compose build
```

Adding a city needs nothing on the Mac. If a new city is published somewhere other than `<site>/<city id>`, add `SITE_URL_<ID>=https://…` to `deploy/macos/.env`.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Log says `deploy/macos/.env is missing` | Step 4. |
| `Cannot connect to the Docker daemon` | Colima isn't running: `colima status`, `colima start`. Check `brew services list` shows colima as started. |
| Runs stop after a restart | Automatic login is off (or FileVault is on), so nothing starts until someone logs in. |
| Workday companies fail with `HTTP Error 429` and the log mentions `cf-mitigated` | Cloudflare has started challenging curl too. Don't escalate to browser impersonation. Set `SKIP_SYSTEMS=workday` in `.env` (saved roles stay up) and look again later. |
| Push fails with `Permission denied (publickey)` | Check `SSH_KEY_PATH` is a full path (the `config` command above), and that the deploy key has write access. |
| `git rebase failed before run` alert | Files were edited in the Mac's clone. `git status`, then `git stash` or `git reset --hard origin/main`. |
| No Healthchecks pings, but runs succeed | `HEALTHCHECK_URL` is empty in `deploy/macos/.env`, or the compose command is missing `--env-file`. |
