#!/usr/bin/env bash
# Reproduce the v2 slice inputs from the public LANL dumps, without ever
# decompressing 7.6 GB of auth.txt to disk.
#
# Pipeline (this is exactly what produced the committed v2 numbers):
#   redteam.txt.gz ──> redteam_sorted.csv, focus_hosts.txt, red_times.txt
#   auth.txt.gz  ──zcat──> sample_auth.awk  ──> auth_sampled.csv   (+ ",label")
#   flows.txt.gz ──zcat──> sample_flows.awk ──> flows_sampled.csv
#   *_sampled.csv ──> downsample.awk (stride 7, keeps every label) ──> *_final.csv
#   *_final.csv ──> scripts/build_slice_v2.py ──> data/processed/lanl_slice.npz
#
# The two samplers keep EVERY red-team edge, keep 1-in-4 (auth) / 1-in-3 (flows)
# benign rows inside a ±3 h window around any red-team timestamp, and 1-in-80 /
# 1-in-60 elsewhere. Only rows touching a red-team-adjacent host survive, and
# self-loops are dropped. Everything is deterministic: no RNG, no shuffling, so
# re-running gives a byte-identical slice.
#
# Usage:  bash scripts/stream_lanl.sh [STRIDE]
# Needs:  data/raw/{auth.txt.gz,flows.txt.gz,redteam.txt.gz}
# Cost:   ~35 min single-core, ~1.5 GB peak disk for the intermediates.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAW="$ROOT/data/raw"
STRIDE="${1:-7}"

# Time bounds: start 24 h before the first red-team event, stop at ~30 days.
T_MIN=64485
T_MAX=2600000

for f in auth.txt.gz redteam.txt.gz; do
  [[ -f "$RAW/$f" ]] || { echo "missing $RAW/$f — see README 'Data'" >&2; exit 1; }
done

echo "[1/5] red-team ground truth"
zcat "$RAW/redteam.txt.gz" | sort -t, -k1,1n > "$RAW/redteam_sorted.csv"
cut -d, -f3,4 "$RAW/redteam_sorted.csv" | tr ',' '\n' | sort -u > "$RAW/focus_hosts.txt"
cut -d, -f1 "$RAW/redteam_sorted.csv" | sort -un > "$RAW/red_times.txt"
echo "      red edges=$(wc -l < "$RAW/redteam_sorted.csv") focus hosts=$(wc -l < "$RAW/focus_hosts.txt")"

echo "[2/5] streaming auth.txt.gz (7.6 GB, never written to disk)"
zcat "$RAW/auth.txt.gz" \
  | awk -v FOCUS="$RAW/focus_hosts.txt" -v RED="$RAW/redteam_sorted.csv" \
        -v TMIN="$T_MIN" -v TMAX="$T_MAX" -f "$RAW/sample_auth.awk" \
  > "$RAW/auth_sampled.csv"
echo "      kept=$(wc -l < "$RAW/auth_sampled.csv") labels=$(awk -F, '$NF==1{c++}END{print c+0}' "$RAW/auth_sampled.csv")"

echo "[3/5] streaming flows.txt.gz"
if [[ -f "$RAW/flows.txt.gz" ]]; then
  zcat "$RAW/flows.txt.gz" \
    | awk -v FOCUS="$RAW/focus_hosts.txt" -v RED="$RAW/redteam_sorted.csv" \
          -v TMIN="$T_MIN" -v TMAX="$T_MAX" -f "$RAW/sample_flows.awk" \
    > "$RAW/flows_sampled.csv"
  echo "      kept=$(wc -l < "$RAW/flows_sampled.csv")"
else
  echo "      flows.txt.gz absent — auth-only slice"
  : > "$RAW/flows_sampled.csv"
fi

echo "[4/5] downsampling 1-in-$STRIDE (every labelled row survives)"
awk -v STRIDE="$STRIDE" -v LABELED=1 -f "$RAW/downsample.awk" \
  "$RAW/auth_sampled.csv" > "$RAW/auth_final.csv"
awk -v STRIDE="$STRIDE" -v LABELED=0 -f "$RAW/downsample.awk" \
  "$RAW/flows_sampled.csv" > "$RAW/flows_final.csv"
echo "      auth=$(wc -l < "$RAW/auth_final.csv") flows=$(wc -l < "$RAW/flows_final.csv")" \
     "labels=$(awk -F, '$NF==1{c++}END{print c+0}' "$RAW/auth_final.csv")"

echo "[5/5] packing numpy slice"
python3 "$ROOT/scripts/build_slice_v2.py"

echo "done — next: python3 train/train_tgn_v2.py --epochs 4"
