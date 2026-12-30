#!/bin/sh
# wait: one backup every night at BACKUP_HOUR | now | check | list | restore-db <file> <database> | restore-files
# A new backup is checked before any old one is removed. Everything is encrypted with BACKUP_PASSWORD.
set -eu
umask 077
export PGHOST=db PGUSER="$POSTGRES_USER" PGPASSWORD="$POSTGRES_PASSWORD"
export RCLONE_CONFIG_FILES_TYPE=s3 RCLONE_CONFIG_FILES_PROVIDER=Minio RCLONE_CONFIG_FILES_ENDPOINT=http://files:9000
export RCLONE_CONFIG_FILES_ACCESS_KEY_ID="$MINIO_ACCESS_KEY" RCLONE_CONFIG_FILES_SECRET_ACCESS_KEY="$MINIO_SECRET_KEY"
OBSCURED=$(rclone obscure "$BACKUP_PASSWORD")
export RCLONE_CONFIG_SAFE_TYPE=crypt RCLONE_CONFIG_SAFE_REMOTE=/backups/files RCLONE_CONFIG_SAFE_PASSWORD="$OBSCURED"
export RCLONE_CONFIG=/dev/null RCLONE_LOG_LEVEL=ERROR
unlock() { openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:BACKUP_PASSWORD -in "$1"; }

backup() {
  name="db-$(date +%Y-%m-%d-%H%M%S).dump.enc"; new="/backups/.$name.part"; plain=$(mktemp)
  trap 'rm -f "$plain" "$new"' EXIT
  pg_dump -Fc -d "$POSTGRES_DB" -f "$plain"
  openssl enc -aes-256-cbc -salt -pbkdf2 -iter 600000 -pass env:BACKUP_PASSWORD -in "$plain" -out "$new"
  # Read it back: it must open with the password and hold the patients table.
  unlock "$new" > "$plain"
  pg_restore --list "$plain" | grep -q 'TABLE DATA public emr_patient ' || { echo "BACKUP FAILED: $name is not complete" >&2; exit 1; }
  mv "$new" "/backups/$name"; rm -f "$plain"
  # Documents: new ones are added, none are ever removed from the backup.
  rclone copy files:patient-bucket safe:patient-bucket
  rclone copy files:facility-bucket safe:facility-bucket
  if [ -n "${BACKUP_COPY_TO:-}" ]; then
    rclone --config /backups/copy-to.conf copy /backups "$BACKUP_COPY_TO" --exclude 'copy-to.conf' --exclude '.*'
    date +%s > /backups/.last-copy
  fi
  date +%s > /backups/.last-good
  # Keep the newest 30, and the first of each month for a year.
  ls -1 /backups | grep -E '^db-[0-9-]+\.dump\.enc$' | sort -r | awk '{m=substr($0,4,7); f[NR]=$0; first[m]=$0; n=NR} END{for(i=31;i<=n;i++){m=substr(f[i],4,7); if(first[m]!=f[i]) print f[i]}}' | while read -r old; do rm -f "/backups/$old"; done
  ls -1 /backups | grep -E '^db-[0-9-]+\.dump\.enc$' | sort -r | tail -n +43 | while read -r old; do rm -f "/backups/$old"; done
  echo "Backup made and checked: $name ($(du -h "/backups/$name" | cut -f1))"
}

case "$1" in
  wait)
    while :; do
      now=$(date +%s); hour=$(date +%H); hour=${hour#0}; min=$(date +%M); min=${min#0}; sec=$(date +%S); sec=${sec#0}
      gap=$(( (${BACKUP_HOUR:-2} - hour) * 3600 - min * 60 - sec )); [ $gap -le 0 ] && gap=$((gap + 86400))
      # After a day switched off, do not wait for the night.
      last=$(cat /backups/.last-good 2>/dev/null || echo 0); [ $((now - last)) -gt 93600 ] && gap=120
      sleep $gap
      sh /backup.sh now || { echo "BACKUP FAILED. Trying again in an hour." >&2; sleep 3600; }
    done ;;
  now) backup ;;
  check)
    last=$(cat /backups/.last-good 2>/dev/null || echo 0)
    [ $(($(date +%s) - last)) -lt 97200 ] || { echo "No good backup in the last 27 hours"; exit 1; }
    [ -z "${BACKUP_COPY_TO:-}" ] || [ $(($(date +%s) - $(cat /backups/.last-copy 2>/dev/null || echo 0))) -lt 97200 ] || { echo "No copy outside this computer in the last 27 hours"; exit 1; }
    echo "Last good backup: $(date -d "@$last" '+%d %b %Y %H:%M')" ;;
  list) ls -1 /backups | grep -E '^db-' | sort -r ;;
  restore-db) # into a database that does not exist yet
    plain=$(mktemp); trap 'rm -f "$plain"' EXIT; unlock "/backups/$(basename "$2")" > "$plain"
    createdb "$3"; pg_restore --no-owner --exit-on-error -d "$3" "$plain"; echo "Restored into $3" ;;
  restore-files) for b in patient-bucket facility-bucket; do rclone mkdir "safe:$b"; rclone copy "safe:$b" "files:$b"; done; echo "Documents restored" ;;
  *) echo "Unknown: $1"; exit 1 ;;
esac
