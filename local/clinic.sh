#!/bin/bash
# The demo clinic, a second customer beside the demo hospital. Needs the hospital's demo running.
# Usage: local/clinic.sh setup (once) | start | stop | connect CODE | manage ...
root="$(cd "$(dirname "$0")/.." && pwd)"; cd "$root" || exit 1
export PATH="$root/care_fe/.node24/bin:$PATH" run="$root/local/run"
env_of() { docker inspect care-backend-1 -f '{{range .Config.Env}}{{println .}}{{end}}' | sed -n "s/^$1=//p"; }
export CARE_PYTHONPATH="$(env_of PYTHONPATH)" CARE_PLUGS="$(env_of ADDITIONAL_PLUGS)"
export CARE_NETWORK="$(docker inspect care-backend-1 -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
dc() { docker compose -f local/clinic.yaml "$@"; }
web_on() { [ -f "$run/clinic.pid" ] && ps -p "$(cat "$run/clinic.pid")" -o command= 2>/dev/null | grep -q vite; }
case "$1" in
  setup)
    [ -f local/clinic.env ] || { umask 077; echo "DJANGO_SECRET_KEY=$(openssl rand -hex 32)" > local/clinic.env
      echo "JWKS_BASE64=$(docker exec care-backend-1 python -c 'from care.utils.jwks.generate_jwk import generate_encoded_jwks as g; print(g())')" >> local/clinic.env; }
    ./local/dc.sh exec -T db psql -U postgres -Atc "select 1 from pg_database where datname='clinic'" | grep -q 1 || ./local/dc.sh exec -T db createdb -U postgres clinic
    for c in "migrate --noinput" sync_permissions_roles sync_valueset; do dc run --rm --entrypoint python backend manage.py $c 2>&1 | tail -1; done
    dc run --rm --entrypoint python backend manage.py shell -c "
import boto3
from django.conf import settings as s
c=boto3.client('s3',endpoint_url='http://minio:9000',aws_access_key_id=s.BUCKET_KEY,aws_secret_access_key=s.BUCKET_SECRET,region_name='ap-south-1')
have={b['Name'] for b in c.list_buckets()['Buckets']}
[c.create_bucket(Bucket=b) for b in ('clinic-patient-bucket','clinic-facility-bucket') if b not in have]" 2>&1 | tail -1 ;;
  screens) # the same app as built for a real server, with this clinic's own settings
    a=https://hospital.invalid
    (cd care_fe && REACT_CARE_API_URL=$a REACT_PUBLIC_URL=$a REACT_APP_COVER_IMAGE=$a/images/icons/pwa-512x512.png REACT_ENABLED_APPS= REACT_SBOM_BASE_URL=$a/sbom NODE_OPTIONS=--max-old-space-size=4096 NODE_ENV=production sh -c 'npm run -s build:meta && npx vite build --outDir ../local/clinic-www --emptyOutDir' > ../local/clinic-build.log 2>&1) || { tail -20 local/clinic-build.log; exit 1; }
    apps=$(sed -n 's/^REACT_ENABLED_APPS="\(.*\)"/\1/p' care_fe/.env.local)
    cat > local/clinic-www/runtime-env.js <<X
window.__CARE_RUNTIME_ENV__ = {REACT_CARE_API_URL:"http://localhost:9020",REACT_PUBLIC_URL:"http://localhost:4100",REACT_APP_TITLE:"Clinic Manager",REACT_ENABLED_APPS:"$apps",REACT_SBOM_BASE_URL:"http://localhost:4100/sbom",REACT_APP_COVER_IMAGE:"http://localhost:4100/images/icons/pwa-512x512.png",REACT_ENABLE_MINIMAL_PATIENT_REGISTRATION:"true",REACT_AUTO_REFRESH_BY_DEFAULT:"true"};
X
    ;;
  start)
    dc up -d --wait
    web_on || { cd care_fe || exit 1
      nohup node node_modules/vite/bin/vite.js preview --outDir ../local/clinic-www --host 127.0.0.1 --port 4100 --strictPort > ../local/clinic.log 2>&1 < /dev/null &
      echo $! > "$run/clinic.pid"; }
    echo "http://localhost:4100" ;;
  stop) web_on && kill "$(cat "$run/clinic.pid")"; rm -f "$run/clinic.pid"; dc stop ;;
  connect) grep -v '^FEATURES_CODE=' local/clinic.env > local/clinic.env.new; echo "FEATURES_CODE=$2" >> local/clinic.env.new; chmod 600 local/clinic.env.new; mv local/clinic.env.new local/clinic.env; dc up -d --wait; dc exec -T backend python manage.py connect_panel 2>/dev/null ;;
  manage) dc exec -T backend python manage.py "${@:2}" ;;
  *) echo "Usage: $0 setup|screens|start|stop|connect CODE|manage ..."; exit 1 ;;
esac
