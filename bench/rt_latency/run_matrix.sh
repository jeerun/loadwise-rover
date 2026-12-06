#!/bin/sh
# Run on the QNX guest (or target) as root, from the directory holding the rt_latency binary.
# Writes one JSON line per condition to rt_latency-results.ndjson.
#
#   sh run_matrix.sh            # 30 s per condition
#   SECONDS_PER_RUN=60 sh run_matrix.sh
#
# Run it twice: once with the Windows host idle (close Gazebo, Isaac and the plant), and once while
# the simulator and plant are running. Comparing the two separates host/VM noise from QNX itself.

set -e
BIN=./rt_latency
S=${SECONDS_PER_RUN:-30}
OUT=rt_latency-results.ndjson
HOST_STATE=${HOST_STATE:-unknown}   # set to idle or busy when you run it

uname -a > rt_latency-uname.txt
pidin info > rt_latency-pidin.txt 2>&1 || true

: > "$OUT"
for LOAD in 0 2 4; do
  for PERIOD in 1000 20000; do
    "$BIN" --label "host=${HOST_STATE},load=${LOAD},period_us=${PERIOD}" \
           --period-us "$PERIOD" --seconds "$S" --priority 40 --load "$LOAD" \
           --ipc-iterations 100000 >> "$OUT"
    tail -n 1 "$OUT"
  done
done
echo "wrote $OUT"
