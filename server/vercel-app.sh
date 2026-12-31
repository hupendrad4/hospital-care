#!/bin/bash
# Starts the server program on Vercel. "prepare" runs once while the image is built.
# Secrets come from the project's settings on Vercel, never from a file here.
set -euo pipefail
cd /app
while IFS='=' read -r k v; do case $k in ''|\#*) ;; *) export "$k=$v" ;; esac; done < /server/plugs.env
# The demo's role buttons. Loaded here only: a real hospital's installation does not have them.
export ADDITIONAL_PLUGS="${ADDITIONAL_PLUGS%]},{\"name\":\"care_demo\",\"package_name\":\"/server/demo\",\"version\":\"\"}]"
export PYTHONPATH="/server:/server/demo:$PYTHONPATH" DJANGO_SETTINGS_MODULE=vercel_settings DJANGO_DEBUG=False
if [ "${1:-}" = prepare ]; then
  export DATABASE_URL=postgres://none:none@localhost/none DJANGO_SECRET_KEY=only-while-building
  JWKS_BASE64=$(python -c 'from care.utils.jwks.generate_jwk import generate_encoded_jwks as g; print(g())'); export JWKS_BASE64
  python manage.py collectstatic --noinput -v 0; python manage.py compilemessages -v 0; exit
fi
# Neon is connected with the prefix HOSPITAL_, because its storage keys arrive empty under their usual AWS_ names.
for n in DATABASE_URL AWS_REGION AWS_ENDPOINT_URL_S3 AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY; do
  p=HOSPITAL_$n; [ -z "${!p:-}" ] || export "$n=${!p}"; [ -n "${!n:-}" ] || echo "setting $n is empty" >&2
done
export AWS_CONFIG_FILE=/server/vercel-aws.ini
: "${DATABASE_URL:?}" "${DJANGO_SECRET_KEY:?}" "${JWKS_BASE64:?}" "${DJANGO_ADMIN_URL:?}"
host=${SITE_HOST:-${VERCEL_PROJECT_PRODUCTION_URL:?}}
export REDIS_URL=${REDIS_URL:-${KV_URL:?}}
export DJANGO_ALLOWED_HOSTS="[\"$host\",\"${VERCEL_URL:-$host}\"]" CSRF_TRUSTED_ORIGINS="[\"https://$host\"]" CORS_ALLOWED_ORIGINS="[\"https://$host\"]"
export CURRENT_DOMAIN="https://$host" BACKEND_DOMAIN="$host" DJANGO_SECURE_HSTS_PRELOAD=False DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=False
export BUCKET_REGION=${AWS_REGION:-ap-southeast-1} BUCKET_KEY=${AWS_ACCESS_KEY_ID:-} BUCKET_SECRET=${AWS_SECRET_ACCESS_KEY:-} BUCKET_ENDPOINT=${AWS_ENDPOINT_URL_S3:-}
export FILE_UPLOAD_BUCKET=patient-bucket FACILITY_S3_BUCKET=facility-bucket
export AUDIT_LOG_ENABLED=true RATELIMIT_IP_META_KEY=HTTP_X_REAL_IP BED_STATUS_AFTER_DISCHARGE=H OTP_QUERYSET_ENABLED=true USE_SMS=False
[ -z "$BUCKET_ENDPOINT" ] || python /server/vercel_files.py &
# Once after each release: new rights and roles, from here because this server remembers them for days.
[ "${VERCEL_ENV:-}" != production ] || python /server/vercel_roles.py &
exec gunicorn --config python:config.gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-80}" --workers 1 --threads 8 --timeout 280 --worker-tmp-dir /dev/shm --access-logfile - --error-logfile -
