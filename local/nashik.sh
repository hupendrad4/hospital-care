#!/bin/bash
# The fictional Nashik hospital, for showing the app to customers. Needs the demo hospital running.
# Usage: local/nashik.sh setup (makes the data; refuses if it exists) | convert | today | screens | start | stop | manage ...
root="$(cd "$(dirname "$0")/.." && pwd)"; cd "$root" || exit 1
export PATH="$root/care_fe/.node24/bin:$PATH" run="$root/local/run"
env_of() { docker inspect care-backend-1 -f '{{range .Config.Env}}{{println .}}{{end}}' | sed -n "s/^$1=//p"; }
export CARE_PYTHONPATH="$(env_of PYTHONPATH)" CARE_PLUGS="$(env_of ADDITIONAL_PLUGS)"
# The role buttons on the sign-in page (server/demo), for the demo only.
CARE_PYTHONPATH+=":/demo"; CARE_PLUGS="${CARE_PLUGS%]},{\"name\":\"care_demo\",\"package_name\":\"/demo\",\"version\":\"\"}]"
export CARE_NETWORK="$(docker inspect care-backend-1 -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
dc() { docker compose -f local/nashik.yaml "$@"; }
sql() { docker exec -i care-db-1 psql -U postgres -v ON_ERROR_STOP=1 "$@"; }
m() { echo "== $*"; dc exec -T backend python manage.py "$@" 2>&1 | grep -vE '^INFO|CSS string' | tail -${LINES_KEPT:-4}; [ "${PIPESTATUS[0]}" = 0 ] || { echo "STOPPED at: $*"; exit 1; }; }
web_on() { [ -f "$run/nashik.pid" ] && ps -p "$(cat "$run/nashik.pid")" -o command= 2>/dev/null | grep -q vite; }
case "$1" in
  setup)
    [ -f local/nashik.env ] || { umask 077; echo "DJANGO_SECRET_KEY=$(openssl rand -hex 32)" > local/nashik.env
      echo "JWKS_BASE64=$(docker exec care-backend-1 python -c 'from care.utils.jwks.generate_jwk import generate_encoded_jwks as g; print(g())')" >> local/nashik.env; umask 022; }
    sql -Atc "select 1 from pg_database where datname='nashik'" | grep -q 1 && { echo "The database nashik exists already. Nothing was changed."; exit 1; }
    docker exec care-db-1 createdb -U postgres nashik
    dc run --rm -T --entrypoint python backend manage.py migrate --noinput 2>&1 | tail -1
    dc up -d --wait backend || exit 1
    m load_fixtures
    m shell -c "
import boto3
from django.conf import settings as s
from care.facility.models import Facility
c=boto3.client('s3',endpoint_url='http://minio:9000',aws_access_key_id=s.BUCKET_KEY,aws_secret_access_key=s.BUCKET_SECRET,region_name='ap-south-1')
have={b['Name'] for b in c.list_buckets()['Buckets']}
[c.create_bucket(Bucket=b) for b in ('nashik-patient-bucket','nashik-facility-bucket') if b not in have]
for f in Facility.objects.filter(name__startswith='OHC '): f.name=f.name.replace('OHC','Demo',1); f.save()"
    id=$(sql -d nashik -Atc "select external_id from facility_facility where name='Demo General Hospital'"); echo "hospital $id"
    m apply_hospital_roles; m load_hospital_roles_demo
    sed 's/localhost:9010/localhost:9030/' local/add_sample_prices.py | python3 - || exit 1
    m load_bed_categories
    dc exec -T backend python manage.py shell < local/fix_demo_setup.py 2>&1 | tail -2
    m load_theatre_stock --facility "$id"; m load_theatre_demo --facility "$id"; m load_insurance_demo --facility "$id"
    for x in shifts payroll kitchen ambulance books gst bloodbank opd; do m "load_${x}_demo" --facility "$id"; done
    "$0" convert; "$0" today ;;
  convert) # rewrites the names and places in the whole database, keeping the old copy until it has worked
    dc stop backend celery
    docker exec care-db-1 pg_dump -U postgres nashik | python3 local/nashik_convert.py > local/run/nashik.sql || exit 1
    docker exec care-db-1 createdb -U postgres nashik_new && sql -q -1 -d nashik_new < local/run/nashik.sql > /dev/null || { docker exec care-db-1 dropdb -U postgres --if-exists nashik_new; echo "STOPPED: the old copy is unchanged"; exit 1; }
    sql -qc "alter database nashik rename to nashik_before" -c "alter database nashik_new rename to nashik"
    docker exec care-db-1 dropdb -U postgres nashik_before; rm local/run/nashik.sql
    docker exec care-redis-1 valkey-cli -n 5 flushdb; dc up -d --wait ;;
  today) # fills today with bookings; run it on the morning of a demo
    dc exec -T backend python manage.py shell < local/nashik_today.py 2>&1 | grep -vE '^INFO|CSS string|objects imported' | tail -6 ;;
  screens)
    a=https://hospital.invalid
    (cd care_fe && REACT_CARE_API_URL=$a REACT_PUBLIC_URL=$a REACT_APP_COVER_IMAGE=$a/images/icons/pwa-512x512.png REACT_ENABLED_APPS= REACT_SBOM_BASE_URL=$a/sbom NODE_OPTIONS=--max-old-space-size=4096 NODE_ENV=production sh -c 'npm run -s build:meta && npx vite build --outDir ../local/nashik-www --emptyOutDir' > ../local/nashik-build.log 2>&1) || { tail -20 local/nashik-build.log; exit 1; }
    apps=$(sed -n 's/^REACT_ENABLED_APPS="\(.*\)"/\1/p' care_fe/.env.local)
    cat > local/nashik-www/runtime-env.js <<X
window.__CARE_RUNTIME_ENV__ = {REACT_CARE_API_URL:"http://localhost:9030",REACT_PUBLIC_URL:"http://localhost:4200",REACT_APP_TITLE:"Hospital Manager",REACT_HOSPITAL_NAME:"Arunatara",REACT_HOSPITAL_KIND:"Multispeciality Hospital",REACT_HOSPITAL_CITY:"Hyderabad",REACT_MAIN_LOGO:JSON.stringify({light:location.origin+"/images/hospitals/arunatara.svg",dark:location.origin+"/images/hospitals/arunatara.svg"}),REACT_ENABLED_APPS:"$apps",REACT_SBOM_BASE_URL:"http://localhost:4200/sbom",REACT_APP_COVER_IMAGE:"http://localhost:4200/images/icons/pwa-512x512.png",REACT_ENABLE_MINIMAL_PATIENT_REGISTRATION:"true",REACT_AUTO_REFRESH_BY_DEFAULT:"true",REACT_DEMO_LOGIN:"true"};
X
    ;;
  start)
    dc up -d --wait
    web_on || { cd care_fe || exit 1
      nohup node node_modules/vite/bin/vite.js preview --outDir ../local/nashik-www --host 127.0.0.1 --port 4200 --strictPort > ../local/nashik.log 2>&1 < /dev/null &
      echo $! > "$run/nashik.pid"; }
    echo "http://localhost:4200" ;;
  stop) web_on && kill "$(cat "$run/nashik.pid")"; rm -f "$run/nashik.pid"; dc stop ;;
  manage) dc exec -T backend python manage.py "${@:2}" ;;
  *) echo "Usage: $0 setup|screens|start|stop|manage ..."; exit 1 ;;
esac
