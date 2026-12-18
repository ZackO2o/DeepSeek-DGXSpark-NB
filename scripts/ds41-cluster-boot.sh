#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Race-free boot wrapper for 4x DGX Spark TP4 cluster (rank 0 head node).
# Waits up to 90s for all 4 management peers to accept SSH, cleans stale locks
# with exact `pkill -x ds41-serve` (never `pkill -f`), and starts the cluster.
# ==============================================================================

export PATH=/usr/local/cuda-13.5/bin:/usr/local/cuda/bin:/root/.cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# Replace with your 4 management IPs and SSH key path:
HOSTS=(198.51.100.11 198.51.100.12 198.51.100.13 198.51.100.14)
SSH_KEY="${DS41_SSH_KEY:-/root/.ssh/cluster_ed25519}"
DS41_DIR="${DS41_DIR:-/root/ds41-fast}"

echo "[ds41-boot] waiting up to 90s for all 4 management peers to accept SSH..."
for attempt in $(seq 1 30); do
  ok=1
  for h in "${HOSTS[@]}"; do
    if ! ssh -i "${SSH_KEY}" -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=3 "$h" true 2>/dev/null; then
      ok=0
      break
    fi
  done
  if [ "$ok" -eq 1 ]; then
    echo "[ds41-boot] all 4 peers reachable on attempt ${attempt}"
    break
  fi
  sleep 3
done

cd "${DS41_DIR}"
"${DS41_DIR}/scripts/cluster_4x_stop.sh" --config cluster.conf || true
for h in "${HOSTS[@]}"; do
  ssh -i "${SSH_KEY}" -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=8 "$h" \
    'pkill -x ds41-serve 2>/dev/null || true; rm -f /root/.cache/ds41-fast-cluster/*.lock; true' || true
done
sleep 2
exec "${DS41_DIR}/scripts/cluster_4x_start.sh" --config cluster.conf
