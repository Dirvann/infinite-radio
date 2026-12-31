#!/bin/bash
# Runs every test. With RADIO_BORROW=http://address:port they use the model of a radio that already runs (started with RADIO_LEND=1),
# otherwise each loads its own. Needs playwright-core (npm install playwright-core, or PLAYWRIGHT_FROM=its project) and CHROME.
# tests/all.sh [folder for results] [song.mp3]
cd "$(dirname "$0")/.."
OUT=${1:-/tmp/infinite-radio-test}; SONG=$2; PY="${ACE_STEP:-$PWD/../ACE-Step-1.5}/.venv/bin/python"
export RADIO_BORROW=${RADIO_BORROW:-} CHROME=${CHROME:-$(ls -d ~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell | tail -1)} PLAYWRIGHT_FROM=${PLAYWRIGHT_FROM:-$PWD}
mkdir -p "$OUT"
export OPENROUTER_API_KEY=       # Tests never spend anything
with() { local port=$1 d; shift; d=$(mktemp -d); RADIO_DATA=$d RADIO_PORT=$port ./start >"$OUT/server-$port.log" 2>&1 & local s=$!; sleep 3; "$@"; local r=$?; kill $s; wait $s 2>/dev/null; rm -rf "$d"; return $r; }
check() { "$@" >"$OUT/$name.txt" 2>&1; echo $? >"$OUT/$name.code"; }
rm -f "$OUT"/*.code
name=writer check $PY tests/writer.py &
name=score check $PY tests/score.py &
name=theory check bash -c "node --no-warnings tests/theory.mjs | $PY tests/theory.py" &
name=picker check with 10291 env timeout 80 node tests/picker.mjs http://127.0.0.1:10291/ "$OUT" &
name=server check timeout 300 $PY tests/server.py &
name=radio check with 10290 timeout 700 node tests/radio.mjs http://127.0.0.1:10290/ "$OUT" "$SONG" &
wait
name=sound check $PY tests/check.py "$OUT"
bad=0
for code in "$OUT"/*.code; do n=$(basename "$code" .code); [ "$(cat "$code")" = 0 ] && echo "ok   $n" || { bad=1; echo "FAIL $n"; grep -v "^ok" "$OUT/$n.txt" | tail -12; }; done
exit $bad
