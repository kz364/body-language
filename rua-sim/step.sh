#!/bin/bash
# step.sh Z : move to commanded Z at the line start, report measured height
cd ~/rua && echo "{\"steps\":[{\"arms\":{\"host3-robot2-arm1\":{\"goal\":{\"position_mm\":[222,-1,$1],\"orientation\":{\"approach\":\"down\",\"jaw_yaw_degrees\":90}},\"max_joint_speed_degrees_per_second\":4}}}]}" | target/debug/rua job run - --purpose "Lower marker 1 mm (commanded $1)" 2>&1 | grep -o '"goal_status":"[a-z]*"'; target/debug/rua state | grep -o '"position_mm":\[[^]]*\]'
