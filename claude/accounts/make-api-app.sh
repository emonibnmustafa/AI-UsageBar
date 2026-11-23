#!/bin/bash
# Make "Claude API": a Claude app copy that runs in third-party (API) mode, no Claude.ai sign-in.
# Base URL and API key are set in the app (Settings > third-party inference / config library).
# Shares Code-tab project and "No folder" chats with the main app, like the account apps.
# Usage: make-api-app.sh ["Claude API"]
set -euo pipefail
NAME="${1:-Claude API}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SUPPORT="$HOME/Library/Application Support"
# Claude keeps third-party data in "<profile>-3p"; deploymentMode 3p there starts it in API mode.
P3="$SUPPORT/$NAME-3p"
API=1 "$DIR/make-app.sh" "$NAME" com.local.claude.api "$NAME"
mkdir -p "$P3"
[ -f "$P3/claude_desktop_config.json" ] || echo '{"deploymentMode":"3p"}' > "$P3/claude_desktop_config.json"
# Start with the gateways already saved in the main app's API mode, if any (copied, never moved).
[ -d "$P3/configLibrary" ] || [ ! -d "$SUPPORT/Claude-3p/configLibrary" ] || cp -R "$SUPPORT/Claude-3p/configLibrary" "$P3/"
echo "Made /Applications/$NAME.app (data: $P3). Open it and pick or add a gateway (base URL + API key)."
