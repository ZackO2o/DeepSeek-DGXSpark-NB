#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Patch knapcio/ds41-fast scripts/cluster_4x_start.sh to accept 2..4 RoCE verbs
# (needed for dual-rail 4-HCA switchless Ring4 topologies on 4x DGX Spark).
# ==============================================================================

TARGET="${1:-/root/ds41-fast/scripts/cluster_4x_start.sh}"

python3 - "${TARGET}" <<'PY'
import sys
path = sys.argv[1]
src = open(path, "r", encoding="utf-8").read()
old = (
    '  [[ "$DS41_VERBS" =~ ^[A-Za-z0-9_]+:[0-9]+,[A-Za-z0-9_]+:[0-9]+$ ]] \\\n'
    '    || die "DS41_VERBS must be exactly two <ib_dev>:<gid_idx> pairs (got \'$DS41_VERBS\')"'
)
new = (
    '  [[ "$DS41_VERBS" =~ ^[A-Za-z0-9_]+:[0-9]+(,[A-Za-z0-9_]+:[0-9]+){1,3}$ ]] \\\n'
    '    || die "DS41_VERBS must be 2-4 <ib_dev>:<gid_idx> pairs (got \'$DS41_VERBS\')"'
)
if new in src:
    print(f"[OK] {path} already supports 2..4 RoCE verbs.")
elif old in src:
    open(path, "w", encoding="utf-8").write(src.replace(old, new, 1))
    print(f"[PATCHED] {path} now accepts 2..4 RoCE verbs.")
else:
    raise SystemExit(f"[ERROR] Expected DS41_VERBS validation regex not found in {path}")
PY
