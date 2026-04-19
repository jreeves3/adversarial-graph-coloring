#!/usr/bin/env bash
# gen-graph.sh — Generate a batch of adversarial graph-colouring CNF instances.
#
# Usage:
#   bash gen-graph.sh [OUTPUT_DIR]
#
# If OUTPUT_DIR is omitted the files are placed in ./cnf_instances/.
#
# Each output file is named:
#   gc_n<N>_k<K>_<SAT|UNSAT>_s<SEED>.cnf
#
# Extend or modify the INSTANCES array below to customise the benchmark set.

set -uo pipefail

PYTHON="python3"
GEN_SCRIPT="$(dirname "$0")/adversarial-graph-coloring.py"
OUTDIR="${1:-$(dirname "$0")/cnf_instances}"

# ═══════════════════════════════════════════════════════════════════════════
#  INSTANCE LIST  —  each entry: "n  k  UNSAT|UNSAT  seed"
#
#  Densities are tuned near the empirical k-colouring phase transition so
#  instances are moderately hard for CDCL solvers:
#    k=3 → avg degree ≈ 4.2   (threshold region)
#    k=4 → avg degree ≈ 6.0
#    k=5 → avg degree ≈ 8.5
# ═══════════════════════════════════════════════════════════════════════════
INSTANCES=(
    # ── 10-colouring ───────────────────────────────────────────────────────
    # "50   10  UNSAT  42"
    "100  10  UNSAT  42"
    "200  10  UNSAT  42"
    "300  10  UNSAT  42"
    # ── 11-colouring ───────────────────────────────────────────────────────
    "50   11  UNSAT  42"
    "100  11  UNSAT  42"
    "200  11  UNSAT  42"
    "300  11  UNSAT  42"
    # ── 12-colouring ───────────────────────────────────────────────────────
    "50   12  UNSAT  42"
    "100  12  UNSAT  42"
    "200  12  UNSAT  42"
    "300  12  UNSAT  42"
    # ── 13-colouring ───────────────────────────────────────────────────────
    "50   13  UNSAT  42"
    "100  13  UNSAT  42"
    "200  13  UNSAT  42"
    "300  13  UNSAT  42"
    # ── 14-colouring ───────────────────────────────────────────────────────
    "50   14  UNSAT  42"
    "100  14  UNSAT  42"
    "200  14  UNSAT  42"
    "300  14  UNSAT  42"
    # ── 15-colouring ───────────────────────────────────────────────────────
    "200  15  UNSAT  42"
)

# ═══════════════════════════════════════════════════════════════════════════
#  SANITY CHECK
# ═══════════════════════════════════════════════════════════════════════════
if [[ ! -f "$GEN_SCRIPT" ]]; then
    echo "ERROR: generator script not found: $GEN_SCRIPT" >&2
    exit 1
fi

# ═══════════════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════════════
mkdir -p "$OUTDIR"

total=${#INSTANCES[@]}
generated=0
failed=0

printf "Generating %d CNF instances → %s\n\n" "$total" "$OUTDIR"

for entry in "${INSTANCES[@]}"; do
    read -r n k sattype seed <<< "$entry"

    filename="${OUTDIR}/adv_gc_n${n}_k${k}_${sattype}_s${seed}.cnf"

    # Run generator; capture stderr for the stats line
    if $PYTHON "$GEN_SCRIPT" "$n" "$k" "$sattype" "$filename" \
               --seed "$seed" 2>/tmp/_gen_stderr; then
        stats=$(< /tmp/_gen_stderr)
        printf "  OK   %-55s  [%s]\n" "$filename" "$stats"
        generated=$((generated + 1))
    else
        printf "  FAIL n=%-4s k=%-2s %-6s seed=%s\n" "$n" "$k" "$sattype" "$seed"
        failed=$((failed + 1))
    fi
done

rm -f /tmp/_gen_stderr

printf "\nDone.  Generated: %d  Failed: %d\n" "$generated" "$failed"
printf "Output directory: %s\n" "$OUTDIR"
