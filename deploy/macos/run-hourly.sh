#!/bin/bash
# One tracker run in Docker on macOS: makes sure Colima is up, then runs the container, which
# pulls, checks every feed, commits and pushes (docker/run.sh). launchd starts this hourly
# (deploy/macos/install.sh); run it by hand to test. Extra arguments go to the tracker, e.g.
#   PUSH=0 deploy/macos/run-hourly.sh --dry-run --workday
set -euo pipefail
cd "$(dirname "$0")/../.."

# launchd starts jobs with a bare PATH; add Homebrew's (Intel and Apple Silicon).
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
echo "== $(date '+%Y-%m-%d %H:%M:%S') =="

if [[ ! -f deploy/macos/.env ]]; then
    echo "deploy/macos/.env is missing: cp deploy/macos/.env.example deploy/macos/.env" >&2
    exit 1
fi

# Colima normally runs as a login service (brew services start colima). Start it if it isn't up,
# e.g. right after a restart.
if ! colima status >/dev/null 2>&1; then
    echo "Colima isn't running; starting it."
    colima start
fi
export DOCKER_HOST="unix://$HOME/.colima/default/docker.sock"

# After a sleep, launchd starts the missed run as soon as the Mac wakes, often before Wi-Fi is
# back. Wait a few minutes for GitHub to answer, rather than failing the run. Each try asks only
# for the headers and allows 20 seconds, since GitHub can be slow to answer on some connections
# (seen 14 Dec 2026: 10-20 seconds while other sites were fine).
github_up() { curl -sI -o /dev/null -m 20 https://github.com; }
for _ in $(seq 8); do
    if github_up; then
        break
    fi
    sleep 5
done
if ! github_up; then
    echo "No connection to github.com after several tries; skipping this run." >&2
    exit 1
fi

# The VM's clock can lag behind the Mac's right after a wake. The tracker stamps roles with the
# time, so fix it before running: ask the VM to resync, and restart Colima if that doesn't work.
vm_drift() {
    local vm
    vm=$(colima ssh -- date +%s 2>/dev/null) || { echo 999999; return; }
    local d=$(( vm - $(date +%s) ))
    echo "${d#-}"
}
if (( $(vm_drift) > 30 )); then
    echo "Colima's clock is off by $(vm_drift)s; resyncing."
    colima ssh -- sudo systemctl restart systemd-timesyncd >/dev/null 2>&1 || true
    sleep 10
    if (( $(vm_drift) > 30 )); then
        echo "Still off; restarting Colima."
        colima restart
    fi
fi

if docker compose version >/dev/null 2>&1; then
    compose=(docker compose)
else
    compose=(docker-compose)
fi
exec "${compose[@]}" --env-file deploy/macos/.env -f docker-compose.yml -f deploy/macos/compose.macos.yml \
    run --rm tracker "$@"
