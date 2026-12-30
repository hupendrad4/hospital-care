#!/bin/bash
# The demo's data for the online site (Vercel + Neon). Only the invented hospital, never a real one.
# Usage: local/online.sh prepare | upload
#   prepare  copies the demo database to "nashik_online" with new random passwords (kept in local/online-logins.env)
#            and makes the server's keys (local/online-server.env, to be pasted into the project's settings on Vercel)
#   upload   sends that copy to Neon. Needs local/online-neon.env, the ".env.local" text from the database's page on Vercel.
#            Refuses if the online database already has data.
set -euo pipefail
cd "$(dirname "$0")/.."; umask 077
sql() { docker exec -i care-db-1 psql -U postgres -v ON_ERROR_STOP=1 "$@"; }
val() { sed -n "s/^$1=//p" local/online-neon.env | head -1 | sed -E "s/^[\"']//; s/[\"']$//"; }
# The logins to show people. Every other login gets a random password that nobody knows.
SHOW="admin care-admin care-doctor care-nurse care-reception care-billing care-pharmacy care-lab care-store care-accounts care-payroll care-insurance care-kitchen care-ambulance care-blood care-staff care-duty"
case "${1:-}" in
  prepare)
    [ -f local/online-server.env ] || { echo "DJANGO_SECRET_KEY=$(openssl rand -hex 32)"; echo "DJANGO_ADMIN_URL=manage-$(openssl rand -hex 6)"
      echo "JWKS_BASE64=$(docker exec nashik-backend-1 python -c 'from care.utils.jwks.generate_jwk import generate_encoded_jwks as g; print(g())')"; } > local/online-server.env
    sql -q -c "drop database if exists nashik_online" -c "create database nashik_online"
    docker exec care-db-1 sh -c 'pg_dump -U postgres --no-owner --no-acl nashik | psql -q -U postgres -v ON_ERROR_STOP=1 nashik_online >/dev/null'
    docker exec -i -e DATABASE_URL=postgres://postgres:postgres@db:5432/nashik_online -e SHOW="$SHOW" nashik-backend-1 python manage.py shell 2>/dev/null <<'P' | grep '^LOGIN ' | sed 's/^LOGIN //' > local/online-logins.env
import os, secrets
from care.users.models import User
show = os.environ["SHOW"].split()
abc = "abcdefghjkmnpqrstuvwxyzACDEFGHJKLMNPQRTUVWXYZ2346789"
for u in User.objects.all():
    p = "-".join("".join(secrets.choice(abc) for _ in range(5)) for _ in range(3)) if u.username in show else secrets.token_urlsafe(32)
    u.set_password(p); u.save(update_fields=["password"])
    if u.username in show: print(f"LOGIN {u.username}={p}")

P
    echo "$(wc -l < local/online-logins.env) logins written to local/online-logins.env" ;;
  upload)
    url=$(val DATABASE_URL_UNPOOLED); [ -n "$url" ] || { echo "local/online-neon.env has no DATABASE_URL_UNPOOLED"; exit 1; }
    export url; n=$(docker exec -e url care-db-1 sh -c 'psql "$url" -Atc "select count(*) from pg_tables where schemaname='"'public'"'"')
    [ "$n" = 0 ] || { echo "The online database already has $n tables. Nothing was changed."; exit 1; }
    docker exec -e url care-db-1 sh -c 'pg_dump -U postgres --no-owner --no-acl nashik_online | psql -q "$url" -v ON_ERROR_STOP=1 --single-transaction >/dev/null'
    q="select (select count(*) from emr_patient)||' patients, '||(select count(*) from emr_encounter)||' visits, '||(select count(*) from emr_invoice)||' bills, '||(select count(*) from users_user)||' logins'"; export q
    echo "here:   $(sql -d nashik_online -Atc "$q")"; echo "online: $(docker exec -e url -e q care-db-1 sh -c 'psql "$url" -Atc "$q"')"
    [ -n "$(val AWS_ENDPOINT_URL_S3)" ] || { echo "No file storage settings (AWS_...) in local/online-neon.env, so no files were copied."; exit 0; }
    AWS_ENDPOINT_URL_S3=$(val AWS_ENDPOINT_URL_S3) AWS_ACCESS_KEY_ID=$(val AWS_ACCESS_KEY_ID) AWS_SECRET_ACCESS_KEY=$(val AWS_SECRET_ACCESS_KEY) AWS_REGION=$(val AWS_REGION)
    export AWS_ENDPOINT_URL_S3 AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_REGION
    docker exec -i -e E="$AWS_ENDPOINT_URL_S3" -e K="$AWS_ACCESS_KEY_ID" -e S="$AWS_SECRET_ACCESS_KEY" -e R="$AWS_REGION" nashik-backend-1 python manage.py shell 2>/dev/null <<'P'
import os, boto3
from botocore.config import Config
from django.conf import settings as s
c = Config(s3={"addressing_style": "path"})
here = boto3.client("s3", endpoint_url="http://minio:9000", aws_access_key_id=s.BUCKET_KEY, aws_secret_access_key=s.BUCKET_SECRET, region_name="ap-south-1", config=c)
there = boto3.client("s3", endpoint_url=os.environ["E"], aws_access_key_id=os.environ["K"], aws_secret_access_key=os.environ["S"], region_name=os.environ["R"], config=c)
have = {b["Name"] for b in there.list_buckets()["Buckets"]}
for a, b in (("nashik-patient-bucket", "patient-bucket"), ("nashik-facility-bucket", "facility-bucket")):
    if b not in have: there.create_bucket(Bucket=b)
    keys = [o["Key"] for o in here.list_objects_v2(Bucket=a).get("Contents", [])]
    for k in keys:
        o = here.get_object(Bucket=a, Key=k); there.put_object(Bucket=b, Key=k, Body=o["Body"].read(), ContentType=o["ContentType"])
    print(b, len(keys), "files copied")

P
    ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac
