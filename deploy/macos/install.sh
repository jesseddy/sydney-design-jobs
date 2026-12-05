#!/bin/bash
# Run the tracker in Docker every hour on this Mac (launchd + Colima).
set -euo pipefail
cd "$(dirname "$0")/../.."
PROJECT_DIR="$(pwd)"
LABEL="com.sydneydesignjobs.docker"
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/sydney-design-jobs.log"

# The older schedule (schedule/install.sh) ran Python directly. Two schedules would mean two
# writers pushing to GitHub, so remove it if it's there.
OLD="com.sydneydesignjobs.tracker"
if launchctl print "gui/$(id -u)/$OLD" >/dev/null 2>&1 || [[ -f "$HOME/Library/LaunchAgents/$OLD.plist" ]]; then
    launchctl bootout "gui/$(id -u)/$OLD" 2>/dev/null || true
    rm -f "$HOME/Library/LaunchAgents/$OLD.plist"
    echo "Removed the older Python schedule ($OLD)."
fi

mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
sed -e "s|__PROJECT_DIR__|$PROJECT_DIR|g" -e "s|__LOG__|$LOG|g" "deploy/macos/$LABEL.plist" > "$TARGET"
chmod +x deploy/macos/run-hourly.sh

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$TARGET"
echo "Installed. The tracker will run in Docker at :17 past every hour."
echo "Log: $LOG"
echo "Run once now: launchctl kickstart gui/$(id -u)/$LABEL"
