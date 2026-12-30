#!/bin/bash
# Makes the server's images from this folder. Usage: server/build.sh [linux/amd64|linux/arm64] [--save]
# Most rented servers are linux/amd64. --save writes one file to carry to the server.
set -euo pipefail
cd "$(dirname "$0")/.."; root=$PWD; export PATH="$root/care_fe/.node24/bin:$PATH"
platform=${1:-linux/$(docker version -f '{{.Server.Arch}}')}; version=${VERSION:-latest}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
www="$work/web/www"; mkdir -p "$www/apps"
echo "Screens"; apps=""
for d in plugs/*/frontend; do n=$(basename "$(dirname "$d")"); (cd "$d" && npm run -s build >"$work/$n.log" 2>&1) || { tail -20 "$work/$n.log"; exit 1; }
  mkdir "$www/apps/$n"; cp -R "$d/dist/." "$www/apps/$n/"; apps+="local/${n}_fe@/apps/$n/assets/remoteEntry.js,"; done
printf '%s' "${apps%,}" > server/www-apps.txt
# The addresses come from the server's own settings, not from this computer's.
(cd care_fe && env REACT_CARE_API_URL=https://hospital.invalid REACT_PUBLIC_URL=https://hospital.invalid REACT_APP_COVER_IMAGE=https://hospital.invalid/images/icons/pwa-512x512.png REACT_ENABLED_APPS= REACT_SBOM_BASE_URL=https://hospital.invalid/sbom NODE_OPTIONS=--max-old-space-size=4096 NODE_ENV=production sh -c 'npm run -s build:meta && npx vite build --outDir "$0" --emptyOutDir' "$www/core" >"$work/core.log" 2>&1) || { tail -30 "$work/core.log"; exit 1; }
cp -R "$www/core/." "$www/"; rm -rf "$www/core"
if grep -rlE 'localhost:(4[01]|90)' "$www" --include='*.js' --include='*.html' | head -3 | grep .; then echo "This computer's address is in the build"; exit 1; fi
cp server/web/* "$work/web/" ; cp care_fe/nginx/runtime-env.sh "$work/web/"
docker build -q --platform "$platform" -t "hospital-web:$version" "$work/web"
echo "Server program"
docker build -q --platform "$platform" -f care/docker/prod.Dockerfile --build-arg APP_VERSION="$version" -t "hospital-core:$version" care
mkdir -p "$work/app/plugs"; path=""; json=""
for d in plugs/*/backend; do n=$(basename "$(dirname "$d")"); mkdir -p "$work/app/plugs/$n"; rsync -a --exclude __pycache__ --exclude tests "$d/src" "$work/app/plugs/$n/"; path+="/plugs/$n/src:"; json+="{\"name\":\"$n\",\"package_name\":\"/plugs/$n\",\"version\":\"\"},"; done
{ echo "PYTHONPATH=${path%:}"; echo "ADDITIONAL_PLUGS=[${json%,}]"; grep -E '^  OTP_' local/compose.override.yaml | grep -vE 'ENABLED|OTP_SMS_' | sed -E "s/^  ([A-Z_]+): ['\"](.*)['\"]$/\1=\2/"; } > server/plugs.env
docker build -q --platform "$platform" --build-arg BASE="hospital-core:$version" -f server/app.Dockerfile -t "hospital-app:$version" "$work/app"
mkdir "$work/files"; cp care/docker/minio/entrypoint.sh "$work/files/"
# Pictures may be read by anyone with the link, never changed: CARE's demo script also lets anyone write.
sed 's/mc anonymous set public/mc anonymous set download/' care/docker/minio/init-script.sh > "$work/files/init-script.sh"; grep -q 'set download' "$work/files/init-script.sh"
docker build -q --platform "$platform" -f server/files.Dockerfile -t "hospital-files:$version" "$work/files"
docker build -q --platform "$platform" -t "hospital-backup:$version" server/backup
if [ "${2:-}" = --save ]; then docker save $(for i in web app files backup; do echo "hospital-$i:$version"; done) | gzip > "server/hospital-images.tar.gz"; ls -lh server/hospital-images.tar.gz; fi
echo "Built for $platform"
