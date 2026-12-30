#!/bin/sh
# Builds every add-on's screens, four at a time.
cd "$(dirname "$0")/.." || exit 1; one() { (cd "$1" && npm run -s build) >"/tmp/b_$(echo "$1"|tr / _).txt" 2>&1 && echo "ok $1" || { echo "FAILED $1"; tail -5 "/tmp/b_$(echo "$1"|tr / _).txt"; }; }
if [ -n "$1" ]; then one "$1"; else ls -d plugs/*/frontend | xargs -P4 -n1 sh local/addons_build.sh; fi
