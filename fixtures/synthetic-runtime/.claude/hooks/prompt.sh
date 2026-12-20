#!/bin/sh
input=$(cat)
case "$input" in
  *BLOCKME*) echo "prompt blocked by exit 2" >&2; exit 2 ;;
  *JSONBLOCK*) printf '{"decision":"block","reason":"prompt blocked by json"}' ;;
  *) echo "Current sprint: 42" ;;
esac
