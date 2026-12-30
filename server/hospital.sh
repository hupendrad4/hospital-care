#!/bin/bash
# The hospital's server. Run: ./hospital.sh help
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; cd "$here"
say() { printf '%s\n' "$*"; }
stop_with() { say "$*" >&2; exit 1; }
secret() { openssl rand -hex "${1:-24}"; }
dc() { docker compose --env-file "$here/stack.env" -f "$here/compose.yml" "$@"; }
manage() { dc exec "$@"; }
need_setup() { [ -f stack.env ] || stop_with "Run ./hospital.sh setup first."; }

setup() {
  [ -f stack.env ] && stop_with "Already set up. The settings are in $here/*.env"
  for f in plugs.env www-apps.txt; do [ -s "$f" ] || stop_with "$f is missing. server/build.sh makes it; copy it here together with the images."; done
  local host=${1:-} files=${2:-} mail=${3:-}
  [ -n "$host" ] || read -rp "Web address of the hospital app (such as app.myhospital.in): " host
  [ -n "$files" ] || read -rp "Second address for documents [files.$host]: " files; files=${files:-files.$host}
  local name=${HOSPITAL_NAME:-} city=${HOSPITAL_CITY:-}
  [ -n "$name" ] || read -rp "Name of the hospital, shown on the sign-in page: " name
  [ -n "$city" ] || read -rp "City: " city
  name=$(printf %s "$name" | tr -d '"$#\\'); city=$(printf %s "$city" | tr -d '"$#\\')
  local https=${HTTPS_PORT:-443} port="" tls="" global=""
  [ "$https" = 443 ] || port=":$https"
  if [ -n "${PRIVATE_CERTIFICATE:-}" ]; then tls="tls internal"
  else [ -n "$mail" ] || read -rp "Email for certificate warnings: " mail; global="email $mail"; fi
  local db files_key admin; db=$(secret); files_key=$(secret); admin="manage-$(secret 4)"
  umask 077
  cat > stack.env <<X
STACK_NAME=${STACK_NAME:-hospital}
VERSION=${VERSION:-latest}
BIND_IP=${BIND_IP:-0.0.0.0}
HTTP_PORT=${HTTP_PORT:-80}
HTTPS_PORT=$https
BACKUP_FOLDER=${BACKUP_FOLDER:-./backups}
X
  cat > db.env <<X
POSTGRES_USER=hospital
POSTGRES_PASSWORD=$db
POSTGRES_DB=hospital
X
  cat > files.env <<X
MINIO_ROOT_USER=hospital
MINIO_ROOT_PASSWORD=$files_key
MINIO_ACCESS_KEY=hospital
MINIO_SECRET_KEY=$files_key
AWS_DEFAULT_REGION=ap-south-1
X
  cat > backup.env <<X
TZ=Asia/Kolkata
BACKUP_HOUR=2
BACKUP_PASSWORD=$(secret 32)
# A second place for the backups. See README.md.
BACKUP_COPY_TO=
X
  cat > web.env <<X
SITE_HOST=$host
FILES_HOST=$files
ADMIN_PATH=$admin
CADDY_TLS=$tls
CADDY_GLOBAL=$global
REACT_CARE_API_URL=https://$host$port
REACT_HOSPITAL_NAME=$name
REACT_HOSPITAL_CITY=$city
REACT_ENABLED_APPS=$(cat www-apps.txt)
REACT_RECAPTCHA_SITE_KEY=
REACT_APP_STORE_API_URL=
REACT_SBOM_BASE_URL=https://$host$port/sbom
REACT_ENABLE_MINIMAL_PATIENT_REGISTRATION=true
REACT_AUTO_REFRESH_BY_DEFAULT=true
REACT_ALLOWED_LOCALES=en,hi,mr
# Turn to "false" after the SMS service works (see README.md).
REACT_DISABLE_PATIENT_LOGIN=true
X
  cat > hospital.env <<X
DJANGO_SETTINGS_MODULE=config.settings.production
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=$(secret 48)
JWKS_BASE64=
DJANGO_ADMIN_URL=$admin
DJANGO_ALLOWED_HOSTS=["$host","localhost"]
CORS_ALLOWED_ORIGINS=["https://$host$port"]
CSRF_TRUSTED_ORIGINS=["https://$host$port"]
DJANGO_SECURE_HSTS_PRELOAD=False
DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=False
CURRENT_DOMAIN=https://$host$port
BACKEND_DOMAIN=$host$port
DATABASE_URL=postgres://hospital:$db@db:5432/hospital
POSTGRES_USER=hospital
POSTGRES_PASSWORD=$db
POSTGRES_HOST=db
POSTGRES_PORT=5432
POSTGRES_DB=hospital
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
GUNICORN_WORKERS=4
BUCKET_REGION=ap-south-1
BUCKET_KEY=hospital
BUCKET_SECRET=$files_key
BUCKET_ENDPOINT=http://files:9000
BUCKET_EXTERNAL_ENDPOINT=https://$files$port
FILE_UPLOAD_BUCKET=patient-bucket
FACILITY_S3_BUCKET=facility-bucket
AUDIT_LOG_ENABLED=true
RATELIMIT_IP_META_KEY=HTTP_X_REAL_IP
BED_STATUS_AFTER_DISCHARGE=H
OTP_QUERYSET_ENABLED=true
$(cat plugs.env)

# Email (password reset). Leave as it is until you have a mail service.
EMAIL_HOST=localhost
EMAIL_PORT=587
EMAIL_USER=
EMAIL_PASSWORD=
EMAIL_FROM=Hospital Manager <noreply@$host>

# SMS through Fast2SMS. README.md says how to fill this in. A kind without a number is not sent.
USE_SMS=False
SMS_BACKEND=care_opd.sms.Fast2Sms
OTP_SMS_LOGIN_CONTENT=login|{otp}
OTP_SMS_RESET_PASSWORD_CONTENT=reset|{otp}
FAST2SMS_KEY=
SMS_SENDER=
SMS_ID_LOGIN=
SMS_ID_RESET=
SMS_ID_BOOKED=
SMS_ID_CANCELLED=
SMS_ID_REMINDER=

# Online payment through Cashfree. README.md says how to fill this in.
CASHFREE_ID=
CASHFREE_SECRET=
# "test" moves no real money, "live" does. Test keys work on this server only while the last line is "true".
CASHFREE_MODE=test
CASHFREE_TEST_ON_SERVER=false
X
  local keys; keys=$(docker run --rm --entrypoint python --env-file hospital.env "hospital-app:${VERSION:-latest}" -c 'from care.utils.jwks.generate_jwk import generate_encoded_jwks as g; print(g())') || { rm -f stack.env; stop_with "Could not make the keys. Is the app image built or loaded?"; }
  awk -v k="$keys" '/^JWKS_BASE64=/{print "JWKS_BASE64=" k; next}{print}' hospital.env > .h && mv .h hospital.env
  mkdir -p "${BACKUP_FOLDER:-backups}"
  say "Settings and passwords are in $here/*.env (only you can read them)."
  say "Copy backup.env to a safe place outside this computer: without it no backup can be opened."
  say "Next: ./hospital.sh start"
}

# A new version may bring new add-ons; the settings made at setup do not know them yet.
refresh_parts() {
  [ -s plugs.env ] && [ -s www-apps.txt ] || return 0
  umask 077
  grep -vE '^(PYTHONPATH|ADDITIONAL_PLUGS)=' hospital.env > .h; grep -E '^(PYTHONPATH|ADDITIONAL_PLUGS)=' plugs.env >> .h; mv .h hospital.env
  grep -v '^REACT_ENABLED_APPS=' web.env > .w; echo "REACT_ENABLED_APPS=$(cat www-apps.txt)" >> .w; mv .w web.env
}

connect() { # the provider's code decides which parts this hospital has
  need_setup; local code=${1:-}
  dc ps --status running --services | grep -qx backend || stop_with "The hospital is not running. Run ./hospital.sh start first."
  [ -n "$code" ] || read -rp "Connection code from the provider's panel: " code
  dc exec -T -e CODE="$code" backend python -c 'import os; from care_features.plan import Code; Code.read(os.environ["CODE"])' 2>/dev/null || stop_with "The connection code is not complete. Copy it again from the panel."
  umask 077; grep -v '^FEATURES_CODE=' hospital.env > .h || true; echo "FEATURES_CODE=$code" >> .h; mv .h hospital.env
  start; dc exec -T backend python manage.py connect_panel 2>&1 | grep -vE 'INFO|WARNING'
}

start() {
  need_setup; refresh_parts; say "Starting. The first time this can take 10 to 30 minutes on a small server."; dc up -d --wait --wait-timeout 1800
  dc exec -T backend python manage.py apply_hospital_roles 2>&1 | grep -vE 'INFO|WARNING' | tail -1
  say "Running: $(grep '^CURRENT_DOMAIN=' hospital.env | cut -d= -f2-)"
}

case "${1:-help}" in
  setup) shift; setup "$@" ;;
  start) start ;;
  connect) connect "${2:-}" ;;
  new-hospital) need_setup; shift; dc exec backend python manage.py start_hospital "$@" ;;
  stop) need_setup; dc stop ;;
  status) need_setup; dc ps --format 'table {{.Service}}\t{{.Status}}'; dc exec -T backup sh /backup.sh check ;;
  logs) need_setup; dc logs --tail 200 "${2:-backend}" ;;
  try-sms) need_setup; [ -n "${2:-}" ] || stop_with "Your own mobile number?"; dc exec backend python manage.py try_sms "$2" ;;
  backup) need_setup; dc exec -T backup sh /backup.sh now ;;
  backups) need_setup; dc exec -T backup sh /backup.sh list ;;
  try-restore) # proves a backup can be used, without touching the live data
    need_setup; file=${2:-$(dc exec -T backup sh /backup.sh list | head -1)}; [ -n "$file" ] || stop_with "No backup yet."
    dc exec -T backup sh /backup.sh restore-db "$file" restore_test
    for t in emr_patient emr_encounter emr_invoice users_user; do printf '%s live/restored: %s/%s\n' "$t" "$(dc exec -T db psql -U hospital -d hospital -Atc "select count(*) from $t")" "$(dc exec -T db psql -U hospital -d restore_test -Atc "select count(*) from $t")"; done
    dc exec -T db dropdb -U hospital restore_test; say "The backup works." ;;
  restore) # keeps the data being replaced under another name
    need_setup; [ -n "${2:-}" ] || stop_with "Which one? See ./hospital.sh backups"
    say "This puts back $2. Everything entered after it will no longer be visible."; read -rp "Type RESTORE to go on: " a; [ "$a" = RESTORE ] || exit 1
    old="before_restore_$(date +%Y%m%d%H%M%S)"
    dc exec -T backup sh /backup.sh restore-db "$2" restored_new
    dc stop web backend worker beat
    dc exec -T db psql -U hospital -d postgres -v ON_ERROR_STOP=1 -c "select pg_terminate_backend(pid) from pg_stat_activity where datname in ('hospital','restored_new')" -c "alter database hospital rename to $old" -c "alter database restored_new rename to hospital" >/dev/null
    dc exec -T backup sh /backup.sh restore-files; start; say "Done. The data from before is kept as $old." ;;
  update) need_setup; dc exec -T backup sh /backup.sh now; start ;;
  help|*) cat <<X
setup          ask for the web address and make all passwords (once)
start | stop | status | logs [part]
new-hospital   create the first hospital and its administrator (once)
connect        put in the code from the provider's panel, which decides the parts
try-sms NUMBER send one test SMS of every kind to your own phone
backup         make a backup now (it also runs every night)
backups        list them
try-restore    prove that the newest backup can be used
restore FILE   put a backup back
update         back up, then start the newly loaded version
X
  ;;
esac
