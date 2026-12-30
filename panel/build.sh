#!/bin/bash
# Makes the panel's image. Usage: panel/build.sh [linux/amd64|linux/arm64] [--save]   Run server/build.sh for the same platform first.
set -euo pipefail
cd "$(dirname "$0")/.."; version=${VERSION:-latest}; platform=${1:-linux/$(docker version -f '{{.Server.Arch}}')}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
rsync -a --exclude data --exclude server --exclude tests --exclude __pycache__ --exclude '*.sh' panel "$work/"
mkdir "$work/care_features"; cp plugs/care_features/backend/src/care_features/{__init__,catalogue,plan}.py "$work/care_features/"
docker build -q --platform "$platform" --build-arg BASE="hospital-core:$version" -f panel/server/Dockerfile -t "hospital-panel:$version" "$work"
if [ "${2:-}" = --save ]; then docker save "hospital-panel:$version" | gzip > panel/server/panel-image.tar.gz; ls -lh panel/server/panel-image.tar.gz; fi
