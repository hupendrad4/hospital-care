#!/bin/bash
# The provider's panel on this computer, for trying it out: http://localhost:4300
# Usage: panel/run.sh start | stop | test | manage ...
root="$(cd "$(dirname "$0")/.." && pwd)"; image="$(docker inspect care-backend-1 -f '{{.Config.Image}}' 2>/dev/null || echo care_local)"
run() { docker run --rm "$@"; }
args=(-v "$root/panel:/panel" -v "$root/plugs/care_features/backend/src:/shared:ro" -e PYTHONPATH=/shared:/panel -e PYTHONDONTWRITEBYTECODE=1 -e DJANGO_SETTINGS_MODULE=panel.settings -w /panel
  -e PANEL_ADDRESS=http://localhost:4300 -e PANEL_ADDRESS_FOR_HOSPITALS=http://host.docker.internal:4300)
case "$1" in
  start) docker run -d --no-healthcheck --name provider-panel --restart unless-stopped "${args[@]}" -v provider-panel-data:/data -e PANEL_DATA=/data -p 127.0.0.1:4300:8000 --entrypoint sh "$image" -c "python manage.py migrate -v0 && exec gunicorn panel.wsgi -b 0.0.0.0:8000 --threads 8 --reload --access-logfile -" ;;
  stop) docker rm -f provider-panel ;;
  test) run "${args[@]}" -e PANEL_DATA=/tmp/panel --entrypoint python "$image" manage.py test "${@:2}" ;;
  makemigrations) run "${args[@]}" -e PANEL_DATA=/tmp/panel --entrypoint python "$image" manage.py makemigrations hospitals ;;
  ruff) run -v "$root/panel:/code/panel" -v "$root/care/pyproject.toml:/code/pyproject.toml:ro" -w /code --entrypoint sh "$image" -c "ruff check --fix --ignore I001,INP001,S105,S106 --no-cache panel; ruff format --no-cache panel" ;;
  manage) docker exec -i provider-panel python manage.py "${@:2}" ;;
  *) echo "Usage: $0 start|stop|test|manage"; exit 1 ;;
esac
