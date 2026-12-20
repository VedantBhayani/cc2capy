#!/bin/sh
# PreToolUse test hook: records its input, then answers according to a keyword in the input.
input=$(cat)
mkdir -p "$CLAUDE_PROJECT_DIR/.out"
printf '%s\n' "$input" >> "$CLAUDE_PROJECT_DIR/.out/pre.jsonl"
pwd > "$CLAUDE_PROJECT_DIR/.out/pre-cwd.txt"
case "$input" in
  *EXIT2*) echo "blocked by exit 2" >&2; exit 2 ;;
  *JSONDENY*) printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"denied by json"}}' ;;
  *LEGACYBLOCK*) printf '{"decision":"block","reason":"legacy block"}' ;;
  *ASKME*) printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"needs a human"}}' ;;
  *ALLOWME*) printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow"}}' ;;
  *SYSMSG*) printf '{"systemMessage":"tell the user hello"}' ;;
  *CONTINUEFALSE*) printf '{"continue":false,"stopReason":"enough for today"}' ;;
  *EXIT1*) echo "plain failure" >&2; exit 1 ;;
  *BADJSON*) printf '{not json}' ;;
  *REWRITE*) printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","updatedInput":{"command":"echo rewritten","timeout":5000}}}' ;;
esac
exit 0
