#!/bin/bash
# Stop running the tracker on a schedule.
LABEL="com.sydneydesignjobs.tracker"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
echo "Removed. The tracker no longer runs on its own."
