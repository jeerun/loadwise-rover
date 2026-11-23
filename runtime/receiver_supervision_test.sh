#!/bin/sh
# Run on the QNX target from the directory containing this script and its two binaries.
set -eu
out=${1:?supply a new evidence directory}
mkdir "$out"
parent_pid=
receiver_pid=
cleanup() {
    if [ -n "$receiver_pid" ]; then kill -KILL "$receiver_pid" 2>/dev/null || :; fi
    if [ -n "$parent_pid" ]; then
        kill -KILL "$parent_pid" 2>/dev/null || :
        wait "$parent_pid" 2>/dev/null || :
    fi
}
trap cleanup 0
trap 'exit 2' HUP INT TERM

await_failure() {
    attempts=0
    while kill -0 "$parent_pid" 2>/dev/null; do
        if [ "$attempts" -ge 5 ]; then
            echo "FAIL: parent still running after receiver exit" >&2
            return 1
        fi
        sleep 1
        attempts=$((attempts + 1))
    done
    if wait "$parent_pid"; then
        echo "FAIL: parent reported success after receiver exit" >&2
        parent_pid=
        return 1
    fi
    parent_pid=
}

./receiver_startup_probe 127.0.0.1 0 "pre-$$" adaptive >"$out/startup.log" 2>&1 &
parent_pid=$!
await_failure
if grep '^READY ' "$out/startup.log" >/dev/null; then
    echo "FAIL: startup advertised an unusable receiver" >&2
    exit 1
fi
grep 'receiver exited 23' "$out/startup.log"

./governord 127.0.0.1 0 "post-$$" adaptive >"$out/running.log" 2>&1 &
parent_pid=$!
attempts=0
while ! grep '^READY ' "$out/running.log" >/dev/null; do
    if [ "$attempts" -ge 5 ] || ! kill -0 "$parent_pid" 2>/dev/null; then
        echo "FAIL: live receiver did not complete its IPC handshake" >&2
        exit 1
    fi
    sleep 1
    attempts=$((attempts + 1))
done
IFS=' ' read -r marker port session adapter governor receiver <"$out/running.log"
[ "$marker" = READY ] && [ "$session" = "post-$$" ] && [ "$adapter" = qnx-pulse ] &&
    [ "$governor" = "governor=$parent_pid" ] || exit 1
case "$receiver" in receiver=*) receiver=${receiver#receiver=} ;; *) exit 1 ;; esac
case "$receiver" in ''|*[!0-9]*) exit 1 ;; esac
[ "$receiver" -gt 1 ] && [ "$receiver" -ne "$parent_pid" ] || exit 1
receiver_pid=$receiver
kill -KILL "$receiver_pid"
receiver_pid=
await_failure
grep 'receiver terminated by signal' "$out/running.log"
echo "PASS: startup failure suppressed READY; loss of the authenticated live receiver stopped its governor"
