cd /tmp/pp || exit 1
chmod 755 procprobe
./procprobe sleep 100 > target.pid &
sleep 1
T=$(cat target.pid)
echo "target pid $T"
ls -ln /proc/$T/
pidin -p $T -F "%a %U %W %N" | tail -n 1
./procprobe read 100 $T
