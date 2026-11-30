#!/usr/bin/env bash
# Run bench.py for one model on both tasks with upstream llama-server (same settings as the 2026-11-14 run:
# 2 slots, 2 threads, 6 GB memory cap, 8,192 context). Resumable: requests already in results/raw.jsonl are skipped.
#   ONLY="Qwen 3.5 0.8B" BOOLQ=150 B77=154 ./run.sh
set -euo pipefail
cd "$(dirname "$0")"
export LC_ALL=C
ONLY=${ONLY:?ONLY=model name from models.tsv}
BOOLQ=${BOOLQ:-150}; B77=${B77:-154}; TASKS=${TASKS:-boolq,banking77}
CONDS=${CONDS:-free,label_only,reasoning_first,label_first}
OUT=${OUT:-results/raw.jsonl}
mkdir -p results/logs
file=$(awk -F'\t' -v n="$ONLY" '$1 == n {print $2}' models.tsv)
[ -n "$file" ] || { echo "unknown model $ONLY" >&2; exit 1; }
slug=$(echo "$ONLY" | tr 'A-Z .' 'a-z--')
cpu_busy() {  # percent of all CPU time busy over 5 s
  read -r _ u n s i w q sq _ < /proc/stat; sleep 5
  read -r _ u2 n2 s2 i2 w2 q2 sq2 _ < /proc/stat
  local busy=$(( (u2+n2+s2+q2+sq2) - (u+n+s+q+sq) )) idle=$(( (i2+w2) - (i+w) ))
  echo $(( 100 * busy / (busy + idle) ))
}
[ -f results/server.tsv ] || printf "model\ttask\tbackground_cpu_pct\tminutes\n" > results/server.tsv
BIN=$PWD/vendor/llama.cpp/build/bin; PORT=11712
trap 'pkill -f "$BIN/llama-server" 2>/dev/null || true' EXIT
bg=$(cpu_busy)
systemd-run --user --scope --quiet -p MemoryMax=6G -p MemorySwapMax=0 \
  env LD_LIBRARY_PATH="$BIN" "$BIN/llama-server" -m "models/$file" --port $PORT -c 8192 -np 2 -t 2 \
  --reasoning off --cache-ram 0 > "results/logs/llama-server-$slug.log" 2>&1 &
until curl -sf "http://127.0.0.1:$PORT/health" >/dev/null; do sleep 0.5; done
for task in ${TASKS//,/ }; do
  limit=$BOOLQ; [ "$task" = banking77 ] && limit=$B77
  t0=$(date +%s)
  python3 bench.py --base "http://127.0.0.1:$PORT" --server llama-server-b11554 --model "$ONLY" --served-model x \
    --task "$task" --conds "$CONDS" --out "$OUT" --limit "$limit"
  printf "%s\t%s\t%s\t%.1f\n" "$ONLY" "$task" "$bg" "$(echo "($(date +%s) - $t0) / 60" | bc -l)" | tee -a results/server.tsv
done
