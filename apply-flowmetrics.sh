#!/usr/bin/env bash
set -euo pipefail
APP_NS="${1:-}"
if [[ -z "${APP_NS}" ]]; then
  echo "Usage: $0 <app-namespace>"
  exit 2
fi
DB_NS="${APP_NS}-db"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sed -e "s/__APP_NS__/${APP_NS}/g" -e "s/__DB_NS__/${DB_NS}/g" "${ROOT_DIR}/observability/flowmetrics.yaml" | oc apply -f -
