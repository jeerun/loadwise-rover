#!/bin/sh
# One run of the scout interference study, on the QNX target.
#
#   sh scout_interference.sh <quiet|tick-timer|clients-below|clients-equal|observer-loss|governor-stall|spin-below>
#
# Run it in a directory that holds scout_balance, scout_statusd, scout_probe and session.txt. It starts
# the status resource manager as an unprivileged user, applies one kind of interference and replays the
# recorded requests at one per 10 ms. Everything it prints is kept as the raw record of the run.
#
# The interfering clients read the status device, so their load is message passing through the
# resource manager. governor-stall makes the governor sleep on tick 1000, which the intake has to
# answer with its timeout and a zero-torque line. spin-below is different in kind: two threads spin
# in user code for five seconds. On a virtual processor that receives no interrupts while it spins,
# that run shows the limit of the virtual machine, not of the scheduler.
CONDITION=$1
OBSERVER=1000:1000
LOAD_MS=34000
TIMER=--high-resolution
FAULT=

# The directory is reused by the series. Nothing from an earlier run may be read as this run's output.
rm -f replay.txt load.txt loss.txt pidin.txt during.txt statusd.log statusd2.log statusd2.pid
./scout_statusd -U $OBSERVER > statusd.log 2>&1 &
STATUSD=$!
sleep 1
echo "===== device ====="
ls -l /dev/loadwise/scout 2>&1
pidin -p $STATUSD -F "%a %N %U %V" 2>&1

LOAD=
case $CONDITION in
  quiet) ;;
  tick-timer) TIMER= ;;
  clients-below)
    ./scout_probe read 8 4 0 $LOAD_MS > load.txt 2>&1 &
    LOAD=$! ;;
  observer-loss)
    ./scout_probe read 8 4 0 $LOAD_MS > load.txt 2>&1 &
    LOAD=$!
    (sleep 10; kill -9 $STATUSD; date -u "+killed %H:%M:%S" > loss.txt; sleep 5
     ./scout_statusd -U $OBSERVER > statusd2.log 2>&1 &
     echo $! > statusd2.pid; date -u "+restarted %H:%M:%S" >> loss.txt) &
    ;;
  clients-equal)
    ./scout_probe read 9 4 0 $LOAD_MS > load.txt 2>&1 &
    LOAD=$! ;;
  governor-stall) FAULT="--stall-tick 1000" ;;
  spin-below)
    ./scout_probe hog 8 2 3000 5000 > load.txt 2>&1 &
    LOAD=$! ;;
  *)
    echo "unknown condition"
    kill $STATUSD
    exit 2 ;;
esac

# Seven seconds into the run: who is running at which priority, and what the device reports.
(sleep 7; pidin -F "%a %b %N %p %J %B" | grep -E "scout_|pid" > pidin.txt 2>&1
 ./scout_probe status > during.txt 2>&1; cat /dev/loadwise/scout >> during.txt 2>&1) &
SNAPSHOT=$!

./scout_balance --period-us 10000 $TIMER $FAULT < session.txt > replay.txt
STATUS=$?
echo "===== exit ====="
echo "$STATUS"
wait $SNAPSHOT
if [ -n "$LOAD" ]; then wait $LOAD; fi

echo "===== pidin ====="
cat pidin.txt
echo "===== during ====="
cat during.txt
echo "===== load ====="
[ -f load.txt ] && cat load.txt
[ -f loss.txt ] && cat loss.txt
echo "===== after ====="
./scout_probe status 2>&1
cat /dev/loadwise/scout 2>&1
echo "===== log ====="
GOVERNOR=$(sed -n '1s/.*governor=\([0-9]*\).*/\1/p' replay.txt)
INTAKE=$(sed -n '1s/.*intake=\([0-9]*\) .*/\1/p' replay.txt)
slog2info -b loadwise_scout 2>/dev/null | grep -E "loadwise_scout\.($GOVERNOR|$INTAKE) "
OBSERVERS=$STATUSD
[ -f statusd2.pid ] && OBSERVERS="$STATUSD|$(cat statusd2.pid)"
slog2info -b loadwise_status 2>/dev/null | grep -E "loadwise_status\.($OBSERVERS) "
echo "===== stop ====="
kill $STATUSD 2>/dev/null
[ -f statusd2.pid ] && kill $(cat statusd2.pid) 2>/dev/null
sleep 1
ls /dev/loadwise/scout 2>&1
cat statusd.log
[ -f statusd2.log ] && cat statusd2.log
echo "===== replay ====="
cat replay.txt
echo "===== end ====="
