#!/bin/bash
# Builds the screens for Vercel into server/vercel-www. Vercel runs this itself (see vercel.json).
# Usage: server/vercel-screens.sh install | build
set -euo pipefail
cd "$(dirname "$0")/.."; root=$PWD; out="$root/server/vercel-www"; logs=$(mktemp -d); export logs out
[ -d care_fe/.node24/bin ] && export PATH="$root/care_fe/.node24/bin:$PATH"
addon() { n=$(basename "$(dirname "$1")"); (cd "$1" && npm run -s build) >"$logs/$n" 2>&1 || { echo "FAILED $n"; tail -20 "$logs/$n"; return 1; }; mkdir -p "$out/apps/$n"; cp -R "$1/dist/." "$out/apps/$n/"; echo "built $n"; }
export -f addon
case "${1:-}" in
  install) printf '%s\n' care_fe plugs/*/frontend | xargs -P 4 -I{} sh -c 'cd "{}" && npm ci --include=dev --no-audit --no-fund --loglevel=error >"$logs/$$" 2>&1 && echo "installed {}" || { tail -20 "$logs/$$"; exit 1; }' ;;
  build)
    rm -rf "$out"
    site="https://${VERCEL_PROJECT_PRODUCTION_URL:-${VERCEL_URL:-hospital.invalid}}"
    (cd care_fe && env REACT_APP_TITLE="Hospital Manager" REACT_APP_META_DESCRIPTION="Appointments, beds, medicines, lab reports and bills. Your whole hospital in one simple system." REACT_CARE_API_URL="$site" REACT_PUBLIC_URL="$site" REACT_APP_COVER_IMAGE="$site/images/icons/pwa-512x512.png" REACT_ENABLED_APPS= REACT_SBOM_BASE_URL="$site/sbom" NODE_OPTIONS=--max-old-space-size=4096 NODE_ENV=production sh -c 'npm run -s build:meta && npx vite build --outDir "$out" --emptyOutDir' >"$logs/core" 2>&1) || { tail -30 "$logs/core"; exit 1; }
    echo "built care_fe"
    printf '%s\n' plugs/*/frontend | xargs -P 2 -I{} bash -c 'addon "{}"'
    apps=""; for d in plugs/*/frontend; do n=$(basename "$(dirname "$d")"); apps+="local/${n}_fe@/apps/$n/assets/remoteEntry.js,"; done
    # The server answers at the same address as the screens, so every preview uses its own.
    cat > "$out/runtime-env.js" <<X
window.__CARE_RUNTIME_ENV__ = {REACT_CARE_API_URL:location.origin,REACT_PUBLIC_URL:location.origin,REACT_APP_TITLE:"Hospital Manager",REACT_HOSPITAL_NAME:"Arunatara",REACT_HOSPITAL_KIND:"Multispeciality Hospital",REACT_HOSPITAL_CITY:"Hyderabad",REACT_MAIN_LOGO:JSON.stringify({light:location.origin+"/images/hospitals/arunatara.svg",dark:location.origin+"/images/hospitals/arunatara.svg"}),REACT_ENABLED_APPS:"${apps%,}",REACT_SBOM_BASE_URL:location.origin+"/sbom",REACT_APP_COVER_IMAGE:location.origin+"/images/icons/pwa-512x512.png",REACT_ENABLE_MINIMAL_PATIENT_REGISTRATION:"true",REACT_AUTO_REFRESH_BY_DEFAULT:"true",REACT_ALLOWED_LOCALES:"en,hi,mr",REACT_DISABLE_PATIENT_LOGIN:"true"};
X
    if grep -rlE 'localhost:(4[01]|90)' "$out" --include='*.js' --include='*.html' | head -3 | grep .; then echo "This computer's address is in the build"; exit 1; fi ;;
  *) echo "Usage: $0 install | build"; exit 1 ;;
esac
