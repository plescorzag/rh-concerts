#!/usr/bin/env bash
set -euo pipefail

ACTION="${1:-}"
APP_NS="${2:-}"
DB_NS="${APP_NS}-db"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  echo "Usage: $0 deploy|delete <app-namespace>"
  echo "Example: $0 deploy mytickets"
}

require_oc() {
  command -v oc >/dev/null 2>&1 || { echo "ERROR: oc CLI not found" >&2; exit 1; }
  oc whoami >/dev/null 2>&1 || { echo "ERROR: not logged in to OpenShift. Run oc login first." >&2; exit 1; }
}

render() {
  sed -e "s/__APP_NS__/${APP_NS}/g" -e "s/__DB_NS__/${DB_NS}/g" "$1"
}

if [[ -z "${ACTION}" || -z "${APP_NS}" ]]; then
  usage
  exit 2
fi

require_oc

case "${ACTION}" in
  deploy)
    echo "Creating projects: ${APP_NS}, ${DB_NS}"
    oc new-project "${APP_NS}" >/dev/null 2>&1 || oc project "${APP_NS}" >/dev/null
    oc label namespace "${APP_NS}" ticketing-demo-role=app --overwrite
    oc new-project "${DB_NS}" >/dev/null 2>&1 || true
    oc label namespace "${DB_NS}" ticketing-demo-role=db --overwrite

    echo "Importing Red Hat Python S2I builder image into ${APP_NS}"
    oc -n "${APP_NS}" apply -f "${ROOT_DIR}/k8s/00-builds.yaml"
    oc -n "${APP_NS}" import-image ubi9-python-311:latest --from=registry.redhat.io/ubi9/python-311:latest --confirm

    echo "Creating PostgreSQL in ${DB_NS}"
    oc -n "${DB_NS}" apply -f "${ROOT_DIR}/k8s/10-db.yaml"

    echo "Creating application DB client secret in ${APP_NS}"
    oc -n "${APP_NS}" delete secret ticketing-db-client --ignore-not-found >/dev/null
    oc -n "${APP_NS}" create secret generic ticketing-db-client \
      --from-literal=database-name=ticketing \
      --from-literal=database-user=ticketing \
      --from-literal=database-password=ticketing-demo-password

    echo "Building frontend with OpenShift S2I, no Docker CLI"
    oc -n "${APP_NS}" start-build ticketing-frontend --from-dir="${ROOT_DIR}/frontend" --follow

    echo "Building backend with OpenShift S2I, no Docker CLI"
    oc -n "${APP_NS}" start-build ticketing-backend --from-dir="${ROOT_DIR}/backend" --follow

    echo "Deploying runtime resources"
    render "${ROOT_DIR}/k8s/20-app-runtime.yaml" | oc -n "${APP_NS}" apply -f -

    echo "Applying NetworkPolicies"
    oc -n "${APP_NS}" apply -f "${ROOT_DIR}/k8s/30-networkpolicy-app.yaml"
    oc -n "${DB_NS}" apply -f "${ROOT_DIR}/k8s/31-networkpolicy-db.yaml"

    echo "Waiting for deployments"
    oc -n "${DB_NS}" rollout status deploy/ticketing-postgres --timeout=180s
    oc -n "${APP_NS}" rollout status deploy/ticketing-backend --timeout=180s
    oc -n "${APP_NS}" rollout status deploy/ticketing-frontend --timeout=180s

    ROUTE="http://$(oc -n "${APP_NS}" get route ticketing-frontend -o jsonpath='{.spec.host}')"
    echo
    echo "Demo deployed. Open: ${ROUTE}"
    echo
    echo "Manual network tools from frontend pod sidecar:"
    echo "  oc -n ${APP_NS} rsh -c nettools deploy/ticketing-frontend"
    echo
    echo "Manual network tools from backend pod sidecar:"
    echo "  oc -n ${APP_NS} rsh -c nettools deploy/ticketing-backend"
    ;;
  delete)
    echo "Deleting projects ${APP_NS} and ${DB_NS}"
    oc delete project "${APP_NS}" --ignore-not-found
    oc delete project "${DB_NS}" --ignore-not-found
    ;;
  *)
    usage
    exit 2
    ;;
esac
