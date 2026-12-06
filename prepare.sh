#!/bin/sh
set -eu
cd "$(dirname "$0")"
arch=${1:-amd64}
case "$arch" in amd64|arm64) ;; *) echo "Use amd64 or arm64"; exit 1;; esac
docker buildx build --platform linux/$arch --load -t afriops-lab:1.0 .
for image in postgres:16 prom/prometheus:v3.0.1 grafana/grafana:11.4.0; do docker pull --platform linux/$arch "$image"; done
docker save -o "afriops-$arch.tar" afriops-lab:1.0 postgres:16 prom/prometheus:v3.0.1 grafana/grafana:11.4.0
