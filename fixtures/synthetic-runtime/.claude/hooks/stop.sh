#!/bin/sh
input=$(cat)
mkdir -p "$CLAUDE_PROJECT_DIR/.out"
printf '%s\n' "$input" >> "$CLAUDE_PROJECT_DIR/.out/stop.jsonl"
case "$input" in
  *'"stop_hook_active":true'*) exit 0 ;;
esac
echo "tests are failing, keep going" >&2
exit 2
