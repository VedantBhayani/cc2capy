#!/bin/sh
input=$(cat)
case "$input" in *'rm -rf'*) echo 'rm -rf is not allowed' >&2; exit 2;; esac
exit 0
