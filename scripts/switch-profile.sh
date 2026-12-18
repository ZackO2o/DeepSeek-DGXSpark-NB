#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROF_DIR="${ROOT_DIR}/profiles"
CONF_FILE="${ROOT_DIR}/cluster.conf"
ACTIVE_FILE="${PROF_DIR}/.active_profile"

usage() {
  cat << 'USAGE'
Usage: switch-profile.sh <ultra8|max64|status>

Profiles:
  ultra8  8-User Ultra-Performance Profile (16 slots = 8 active + 8 parked,
          8.39M KV, R=32 HFD-1214, 20 GiB/node Engram [80 GiB cluster],
          DS41_ENGRAM_DRAFT_PREFETCH_L14=1, 0-ULP lossless)
  max64   High-Concurrency General Profile (64 slots, 12.58M KV,
          16 GiB/node Engram [64 GiB cluster], up to 64 concurrent slots)
  status  Show active profile, live engine flags, and 4-node memory/RDMA health
USAGE
}

show_status() {
  local active="unknown"
  [ -f "$ACTIVE_FILE" ] && active="$(cat "$ACTIVE_FILE")"
  echo "=== DS41-FAST CLUSTER PROFILE STATUS ==="
  echo "Active Profile : ${active}"
  echo "Config File    : ${CONF_FILE}"
  grep -E "^(DS41_MAX_SLOTS|DS41_KV_TOKENS)=" "$CONF_FILE" || true
  echo -n "Health (8199)  : "
  curl -fsS --max-time 3 http://127.0.0.1:8199/health 2>/dev/null || echo "UNREACHABLE"
  echo ""
  echo "--- Live Engine Boot Summary ---"
  grep -E "HFD-1214|ds41_engram|Engram runtime ready|READY engine=" /root/.cache/ds41-fast-cluster/rank0.log 2>/dev/null | tail -n 4 || true
  echo "--- 4-Node Health ---"
  # shellcheck disable=SC1090
  source "$CONF_FILE"
  for h in "${DS41_HOSTS[@]}"; do
    ssh -n -o StrictHostKeyChecking=no -o ConnectTimeout=4 "root@${h}" '
      pid=$(pgrep -f "ds41-serve" | head -n 1 || true)
      mem=$(awk "/^MemAvailable:/{print int(\$2/1024)}" /proc/meminfo)
      gpu=$(nvidia-smi --query-gpu=temperature.gpu,power.draw,clocks.gr --format=csv,noheader 2>/dev/null || echo "n/a")
      printf "  %-12s pid=%-7s MemAvail=%5d MiB  GPU=%s\n" "$(hostname)" "${pid:-DEAD}" "$mem" "$gpu"
    '
  done
}

cmd="${1:-}"
case "$cmd" in
  status)
    show_status
    ;;
  ultra8|max64)
    src="${PROF_DIR}/${cmd}.conf"
    [ -f "$src" ] || { echo "ERROR: Profile not found: $src" >&2; exit 1; }
    echo ">>> Switching cluster profile to: ${cmd}"
    cp -a "$src" "$CONF_FILE"
    echo "$cmd" > "$ACTIVE_FILE"
    "${ROOT_DIR}/scripts/cluster_4x_stop.sh" --config "$CONF_FILE" || true
    sleep 2
    "${ROOT_DIR}/scripts/cluster_4x_start.sh" --config "$CONF_FILE"
    sleep 2
    show_status
    ;;
  *)
    usage
    exit 1
    ;;
esac
