#!/usr/bin/env bash
set -euo pipefail

ACTION="${1:-}"
APP_NS="${2:-}"
NETOBS_NS="${3:-netobserv}"
DB_NS="${APP_NS}-db"
PATCH_FLOWCOLLECTOR="${PATCH_FLOWCOLLECTOR:-true}"

if [[ -z "${ACTION}" || -z "${APP_NS}" ]]; then
  echo "Usage: $0 deploy|delete <app-namespace> [netobserv-namespace]"
  echo "Example: $0 deploy mytickets"
  exit 1
fi

if ! command -v oc >/dev/null 2>&1; then
  echo "ERROR: oc CLI not found"
  exit 1
fi

require_project() {
  local ns="$1"
  if ! oc get ns "${ns}" >/dev/null 2>&1; then
    echo "ERROR: namespace '${ns}' does not exist"
    exit 1
  fi
}

patch_flowcollector() {
  echo "Patching FlowCollector/cluster..."
  oc patch flowcollector cluster --type='merge' -p '
{
  "spec": {
    "agent": {
      "type": "eBPF",
      "ebpf": {
        "privileged": true,
        "features": [
          "DNSTracking",
          "PacketDrop",
          "FlowRTT"
        ]
      }
    },
    "processor": {
      "slicesConfig": {
        "enable": true,
        "collectionMode": "AllowList"
      },
      "metrics": {
        "includeList": [
          "namespace_flows_total",
          "workload_ingress_bytes_total",
          "workload_egress_bytes_total",
          "namespace_ingress_packets_total",
          "namespace_egress_packets_total",
          "workload_ingress_packets_total",
          "workload_egress_packets_total",
          "namespace_drop_packets_total",
          "namespace_drop_bytes_total",
          "namespace_rtt_seconds",
          "namespace_dns_latency_seconds"
        ]
      }
    }
  }
}'
}

apply_slices() {
  echo "Applying FlowCollectorSlice resources..."
  cat <<EOF | oc apply -f -
apiVersion: flows.netobserv.io/v1alpha1
kind: FlowCollectorSlice
metadata:
  name: ticketing-app-slice
  namespace: ${APP_NS}
spec:
  sampling: 1
---
apiVersion: flows.netobserv.io/v1alpha1
kind: FlowCollectorSlice
metadata:
  name: ticketing-db-slice
  namespace: ${DB_NS}
spec:
  sampling: 1
EOF
}

apply_flowmetrics() {
  echo "Applying FlowMetric resources..."
  cat <<EOF | oc apply -f -
apiVersion: flows.netobserv.io/v1alpha1
kind: FlowMetric
metadata:
  name: ticketing-dns-failures
  namespace: ${NETOBS_NS}
spec:
  metricName: ticketing_dns_failures_total
  type: Counter
  labels:
    - SrcK8S_Namespace
    - DnsFlagsResponseCode
  filters:
    - field: DnsFlagsResponseCode
      matchType: Presence
    - field: DnsFlagsResponseCode
      matchType: NotEqual
      value: NOERROR
    - field: SrcK8S_Namespace
      matchType: MatchRegex
      value: ^(${APP_NS}|${DB_NS})$
  charts:
    - dashboardName: Ticketing App
      sectionName: DNS
      title: DNS failures
      type: SingleStat
      unit: ""
      queries:
        - promQL: sum(rate(\$METRIC[5m]))
          legend: DNS failures
          top: 1
---
apiVersion: flows.netobserv.io/v1alpha1
kind: FlowMetric
metadata:
  name: ticketing-packet-drops
  namespace: ${NETOBS_NS}
spec:
  metricName: ticketing_packet_drops_total
  type: Counter
  valueField: PktDropPackets
  labels:
    - SrcK8S_Namespace
    - DstK8S_Namespace
    - PktDropLatestDropCause
  filters:
    - field: PktDropPackets
      matchType: Presence
    - field: PktDropLatestDropCause
      matchType: Presence
    - field: SrcK8S_Namespace
      matchType: MatchRegex
      value: ^(${APP_NS}|${DB_NS})$
  charts:
    - dashboardName: Ticketing App
      sectionName: Drops
      title: Packet drops
      type: SingleStat
      unit: pps
      queries:
        - promQL: sum(rate(\$METRIC[5m]))
          legend: Packet drops
          top: 1
---
apiVersion: flows.netobserv.io/v1alpha1
kind: FlowMetric
metadata:
  name: ticketing-db-rtt
  namespace: ${NETOBS_NS}
spec:
  metricName: ticketing_db_rtt_seconds
  type: Histogram
  valueField: TimeFlowRttNs
  divider: "1000000000"
  buckets:
    - ".001"
    - ".005"
    - ".01"
    - ".02"
    - ".05"
    - ".1"
    - ".25"
    - ".5"
    - "1"
    - "2"
    - "5"
  labels:
    - SrcK8S_Namespace
    - DstK8S_Namespace
    - DstK8S_OwnerName
    - DstPort
  filters:
    - field: SrcK8S_Namespace
      matchType: Equal
      value: ${APP_NS}
    - field: DstK8S_Namespace
      matchType: Equal
      value: ${DB_NS}
    - field: TimeFlowRttNs
      matchType: Presence
  charts:
    - dashboardName: Ticketing App
      sectionName: Latency
      title: DB RTT p95
      type: SingleStat
      unit: seconds
      queries:
        - promQL: histogram_quantile(0.95, sum(rate(\$METRIC_bucket[5m])) by (le))
          legend: DB RTT p95
          top: 1
EOF
}

delete_resources() {
  echo "Deleting Ticketing NetObserv resources..."
  oc -n "${APP_NS}" delete flowcollectorslice ticketing-app-slice --ignore-not-found
  oc -n "${DB_NS}" delete flowcollectorslice ticketing-db-slice --ignore-not-found
  oc -n "${NETOBS_NS}" delete flowmetric ticketing-dns-failures --ignore-not-found
  oc -n "${NETOBS_NS}" delete flowmetric ticketing-packet-drops --ignore-not-found
  oc -n "${NETOBS_NS}" delete flowmetric ticketing-db-rtt --ignore-not-found
}

show_queries() {
  cat <<EOF

PromQL examples:

sum(rate(ticketing_dns_failures_total[5m])) by (SrcK8S_Namespace,DnsFlagsResponseCode)

sum(rate(ticketing_packet_drops_total[5m])) by (SrcK8S_Namespace,DstK8S_Namespace,PktDropLatestDropCause)

histogram_quantile(
  0.95,
  sum(rate(ticketing_db_rtt_seconds_bucket[5m])) by (le,DstK8S_OwnerName,DstPort)
)

Console:
  Observe -> Metrics
  Observe -> Dashboards -> Ticketing App

EOF
}

case "${ACTION}" in
  deploy)
    require_project "${APP_NS}"
    require_project "${DB_NS}"
    require_project "${NETOBS_NS}"
#    PATCH_FLOWCOLLECTOR= "false"
    if [[ "${PATCH_FLOWCOLLECTOR}" == "true" ]]; then
      echo "# patch flowcollector"
    else
      echo "Skipping FlowCollector patch because PATCH_FLOWCOLLECTOR=false"
    fi

    apply_slices
    apply_flowmetrics
    show_queries
    ;;
  delete)
    delete_resources
    ;;
  *)
    echo "Usage: $0 deploy|delete <app-namespace> [netobserv-namespace]"
    exit 1
    ;;
esac

