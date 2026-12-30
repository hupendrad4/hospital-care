#!/bin/bash
# The provider's panel on its server. Run: ./panel.sh help
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; cd "$here"
dc() { docker compose --env-file "$here/stack.env" -f "$here/compose.yml" "$@"; }
ready() { [ -f stack.env ] || { echo "Run ./panel.sh setup first." >&2; exit 1; }; }
case "${1:-help}" in
  setup)
    [ -f stack.env ] && { echo "Already set up." >&2; exit 1; }
    host=${2:-}; [ -n "$host" ] || read -rp "Web address of the panel (such as panel.mycompany.in): " host
    echo "PANEL_HOST=$host" > stack.env; dc up -d --wait
    echo "Now make your own sign-in:"; dc exec panel python manage.py createsuperuser ;;
  start) ready; dc up -d --wait ;;
  stop) ready; dc stop ;;
  person) ready; dc exec panel python manage.py createsuperuser ;;
  password) ready; dc exec panel python manage.py changepassword "${2:?whose?}" ;;
  code) ready; dc exec -T panel python manage.py connection_code "${2:?name of the hospital}" ;;
  backup) # holds the signing key: keep it somewhere safe
    ready; umask 077; mkdir -p backups; file="backups/panel-$(date +%Y-%m-%d-%H%M%S).tar.gz"
    dc exec -T panel python -c "
import io, sqlite3, sys, tarfile
source, copy = sqlite3.connect('/data/panel.sqlite3'), sqlite3.connect('/tmp/panel.sqlite3')
source.backup(copy); copy.close()
with tarfile.open(fileobj=sys.stdout.buffer, mode='w|gz') as out:
    out.add('/tmp/panel.sqlite3', 'panel.sqlite3')
    for name in ('secret.key', 'signing.key'): out.add('/data/' + name, name)" > "$file"
    tar -tzf "$file" | grep -q signing.key; echo "$here/$file" ;;
  restore) ready; [ -f "${2:-}" ] || { echo "Which file?" >&2; exit 1; }
    "$0" backup; dc stop panel; dc run --rm -T --entrypoint sh panel -c "rm -f /data/panel.sqlite3-*; tar -xzf - -C /data" < "$2"; dc up -d --wait ;;
  help|*) cat <<X
setup [ADDRESS]  start the panel and make your sign-in (once)
start | stop
person           one more person who may use the panel
password NAME    change a password
code HOSPITAL    print a new connection code
backup           one file with everything, the signing key too. Keep it safe
restore FILE     put a backup back
X
  ;;
esac
