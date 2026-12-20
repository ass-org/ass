#!/usr/bin/env bash
# macOS double-clickable launcher for ASS Workspace Shell with contextual PS1.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export ASS_PS1='\u@\h:\w\$ '
exec "$SCRIPT_DIR/shell"
