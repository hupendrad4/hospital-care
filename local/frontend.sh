#!/bin/bash
# Usage: ./frontend.sh start | stop | status
# Serves the web app (4000) and the theatre (4181), insurance (4182)
# beds (4183), reports (4184) and staff duty (4185) screens.
# All are reachable only from this Mac. Stop only touches processes started here.
root="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$root/care_fe/.node24/bin:$PATH"
run="$root/local/run"; mkdir -p "$run"

alive() { [ -f "$run/$1.pid" ] && ps -p "$(cat "$run/$1.pid")" -o command= 2>/dev/null | grep -q vite; }

start_one() { # name dir port args...
  local name=$1 dir=$2 port=$3; shift 3
  if alive "$name"; then echo "$name already running"; return; fi
  cd "$dir" || return 1
  nohup node node_modules/vite/bin/vite.js "$@" --host 127.0.0.1 --port "$port" --strictPort \
    > "$root/local/$name.log" 2>&1 < /dev/null &
  echo $! > "$run/$name.pid"
  echo "$name starting on http://localhost:$port"
}

case "$1" in
  start)
    start_one theatre "$root/plugs/care_theatre/frontend" 4181 preview
    start_one insurance "$root/plugs/care_insurance/frontend" 4182 preview
    start_one beds "$root/plugs/care_beds/frontend" 4183 preview
    start_one reports "$root/plugs/care_reports/frontend" 4184 preview
    start_one shifts "$root/plugs/care_shifts/frontend" 4185 preview
    start_one payroll "$root/plugs/care_payroll/frontend" 4186 preview
    start_one kitchen "$root/plugs/care_kitchen/frontend" 4187 preview
    start_one ambulance "$root/plugs/care_ambulance/frontend" 4188 preview
    start_one books "$root/plugs/care_books/frontend" 4190 preview
    start_one bloodbank "$root/plugs/care_bloodbank/frontend" 4189 preview
    start_one opd "$root/plugs/care_opd/frontend" 4191 preview
    if ! pgrep -f "fake-cashfree.mjs" >/dev/null; then # plays the payment company in the demo
      nohup node "$root/local/e2e/fake-cashfree.mjs" > "$root/local/payments.log" 2>&1 < /dev/null &
      echo $! > "$run/payments.pid"
    fi
    (cd "$root/care_fe" && node ./scripts/generate-build-version.js)
    start_one frontend "$root/care_fe" 4000
    ;;
  stop)
    if [ -f "$run/payments.pid" ] && ps -p "$(cat "$run/payments.pid")" -o command= | grep -q fake-cashfree; then kill "$(cat "$run/payments.pid")"; fi
    rm -f "$run/payments.pid"
    for n in frontend theatre insurance beds reports shifts payroll kitchen ambulance books bloodbank opd; do
      if alive "$n"; then kill "$(cat "$run/$n.pid")" && echo "$n stopped"; else echo "$n not running"; fi
      rm -f "$run/$n.pid"
    done
    ;;
  status) for n in frontend theatre insurance beds reports shifts payroll kitchen ambulance books bloodbank opd; do alive "$n" && echo "$n running" || echo "$n stopped"; done ;;
  *) echo "Usage: $0 start|stop|status"; exit 1 ;;
esac
