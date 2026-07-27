## 공통 OOC 제약 — 모듈 전용 xdc가 없을 때 사용
## 150 MHz 배포 클럭 기준 (6.667 ns). 모듈별로 더 빡빡하게 보려면 전용 xdc를 둘 것.
create_clock -period 6.667 -name clk [get_ports clk]
set data_in [get_ports -filter {DIRECTION == IN && NAME !~ "*clk*"}]
if {[llength $data_in] > 0} {
  set_input_delay  -clock clk 1.000 $data_in -min
  set_input_delay  -clock clk 2.000 $data_in -max
}
if {[llength [all_outputs]] > 0} {
  set_output_delay -clock clk 1.000 [all_outputs] -min
  set_output_delay -clock clk 2.000 [all_outputs] -max
}
