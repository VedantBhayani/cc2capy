#!/bin/sh
# Appends the hook input to .out/<name>.jsonl.
mkdir -p "$CLAUDE_PROJECT_DIR/.out"
printf '%s\n' "$(cat)" >> "$CLAUDE_PROJECT_DIR/.out/$1.jsonl"
