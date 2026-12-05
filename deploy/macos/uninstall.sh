#!/bin/bash
# Stop running the tracker in Docker on a schedule.
LABEL="com.sydneydesignjobs.docker"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
echo "Removed. The tracker no longer runs on its own."
