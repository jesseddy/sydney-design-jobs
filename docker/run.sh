#!/usr/bin/env bash
set -euo pipefail

# Runner entrypoint for sydney-design-jobs.
#
# Modes:
#   PUSH=0 (default): runs `python3 -m tracker "$@"` locally against /repo (great for dev/testing).
#   PUSH=1:           pulls latest main, runs `python3 -m tracker`, commits & pushes updated data/site
#                     files back to origin/main, and pings optional HEALTHCHECK_URL / ALERT_WEBHOOK_URL.

REPO_DIR="${REPO_DIR:-/repo}"
PUSH="${PUSH:-0}"
GIT_BRANCH="${GIT_BRANCH:-main}"
GIT_AUTHOR_NAME="${GIT_AUTHOR_NAME:-sydney-design-jobs-bot}"
GIT_AUTHOR_EMAIL="${GIT_AUTHOR_EMAIL:-sydney-design-jobs-bot@users.noreply.github.com}"

cd "$REPO_DIR"

ping_healthcheck() {
    local suffix="${1:-}"
    if [[ -n "${HEALTHCHECK_URL:-}" ]]; then
        curl -fsS -m 10 --retry 3 "${HEALTHCHECK_URL%/}${suffix}" >/dev/null || true
    fi
}

send_alert() {
    local msg="$1"
    if [[ -n "${ALERT_WEBHOOK_URL:-}" ]]; then
        curl -fsS -m 10 -X POST -d "$msg" "$ALERT_WEBHOOK_URL" >/dev/null || true
    fi
}

# With rootful Docker, files the container writes into the bind-mounted repo (data/, site/,
# .git/objects) would be owned by root, which breaks git on the host later. If HOST_UID is set,
# hand everything back to that user when the run ends. Leave HOST_UID empty with rootless
# Podman/Docker, where the container's root already is your user.
restore_ownership() {
    if [[ -n "${HOST_UID:-}" ]]; then
        chown -R "$HOST_UID:${HOST_GID:-$HOST_UID}" "$REPO_DIR" || true
    fi
}
trap restore_ownership EXIT

if [[ "$PUSH" != "1" ]]; then
    python3 -m tracker "$@"
    exit $?
fi

# Configure git safely for bind-mounted host repositories (macOS/Fedora UID differences).
git config --global --add safe.directory "$REPO_DIR"
git config user.name "$GIT_AUTHOR_NAME"
git config user.email "$GIT_AUTHOR_EMAIL"

# If an SSH deploy key is mounted (read-only), copy it to /tmp with strict 600 perms so
# OpenSSH accepts it regardless of host file ownership/permissions.
if [[ -f /run/secrets/deploy_key ]]; then
    cp /run/secrets/deploy_key /tmp/deploy_key
    chmod 600 /tmp/deploy_key
    export GIT_SSH_COMMAND="ssh -i /tmp/deploy_key -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=/tmp/known_hosts"
fi

echo "== Syncing $GIT_BRANCH from origin =="
if ! git fetch origin "$GIT_BRANCH"; then
    send_alert "sydney-design-jobs: git fetch failed on $(hostname)"
    ping_healthcheck "/fail"
    exit 1
fi

if ! git rebase "origin/$GIT_BRANCH"; then
    git rebase --abort || true
    send_alert "sydney-design-jobs: git rebase failed before run on $(hostname)"
    ping_healthcheck "/fail"
    exit 1
fi

echo "== Running tracker =="
set +e
python3 -m tracker "$@"
tracker_rc=$?
set -e

# Always save & publish updated results even if one feed has failed 3+ runs in a row (rc=1),
# matching .github/workflows/track.yml behaviour.
git add data/ site/
if git diff --cached --quiet; then
    echo "No data changes to commit."
else
    git commit -m "Job feed update $(date -u +%Y-%m-%dT%H:%MZ)"
    if ! git pull --rebase origin "$GIT_BRANCH"; then
        git rebase --abort || true
        send_alert "sydney-design-jobs: git pull --rebase conflict after run on $(hostname)"
        ping_healthcheck "/fail"
        exit 1
    fi
    if ! git push origin "$GIT_BRANCH"; then
        send_alert "sydney-design-jobs: git push failed on $(hostname)"
        ping_healthcheck "/fail"
        exit 1
    fi
    echo "Pushed feed update to origin/$GIT_BRANCH."
fi

if [[ "$tracker_rc" -ne 0 ]]; then
    send_alert "sydney-design-jobs: tracker exited with code $tracker_rc on $(hostname): a feed failed 3+ runs in a row (see data/status.json) or the tracker crashed (see journalctl -u sydney-design-jobs)"
    ping_healthcheck "/fail"
    exit "$tracker_rc"
fi

ping_healthcheck ""
echo "== Done =="
