cd /tmp/np || exit 1
chmod 755 nameprobe
NAMES="lwfc_traffic lwfc_cell_door_f lwfc_cell_lift_w lwfc_cell_conveyor_b"
secpol -Q
pidin -F "%a %32_ %n" | grep lwfc_
for T in lwfc_gw_t lwfc_statusd_t lwfc_cell_door_f_t lwfc_cell_lift_w_t lwfc_cell_conveyor_b_t lwfc_traffic_t lwfc_super_t; do
  echo "== on -T $T ./nameprobe $NAMES"
  on -T $T ./nameprobe $NAMES
done
echo "== the shell that ran this script, without on -T:"
pidin -p $$ -F "%a %32_ %n"
echo "== ./nameprobe $NAMES"
./nameprobe $NAMES
pidin -F "%a %32_ %n" | grep -c lwfc_
