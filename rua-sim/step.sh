#!/bin/bash
# step.sh Z X Y : move straight to commanded (X, Y, Z) slowly and report the measured position.
# X and Y are REQUIRED so the arm never moves somewhere unexpected.
set -e
if [ $# -ne 3 ]; then echo "usage: step.sh Z X Y" >&2; exit 2; fi
Z=$1; X=$2; Y=$3
cd ~/rua
printf '{"steps":[{"arms":{"host3-robot2-arm1":{"goal":{"position_mm":[%s,%s,%s],"orientation":{"approach":"down","jaw_yaw_degrees":90}},"max_joint_speed_degrees_per_second":4}}}]}' "$X" "$Y" "$Z" \
  | target/debug/rua job run - --purpose "Step marker to ($X, $Y, $Z)" 2>&1 | grep -o '"goal_status":"[a-z]*"'
target/debug/rua state | grep -o '"position_mm":\[[^]]*\]'
