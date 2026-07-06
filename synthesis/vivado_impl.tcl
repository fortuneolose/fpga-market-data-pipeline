set script_dir [file dirname [file normalize [info script]]]
set root_dir [file dirname $script_dir]
set part [expr {$argc > 0 ? [lindex $argv 0] : "xc7a100tcsg324-1"}]
set period_ns [expr {$argc > 1 ? [lindex $argv 1] : "10.000"}]
set output_dir [expr {$argc > 2 ? [file normalize [lindex $argv 2]] : [file join $root_dir build vivado]}]
file mkdir $output_dir
read_verilog -sv [file join $root_dir rtl udp_market_pipeline.sv]
synth_design -top udp_market_pipeline -part $part -mode out_of_context -flatten_hierarchy rebuilt
create_clock -name core_clk -period $period_ns [get_ports clk]
set_clock_uncertainty 0.100 [get_clocks core_clk]
set_false_path -from [get_ports rst_n]
write_checkpoint -force [file join $output_dir post_synth.dcp]
report_utilization -file [file join $output_dir utilization_synth.rpt]
opt_design
place_design
phys_opt_design
route_design
write_checkpoint -force [file join $output_dir post_route.dcp]
report_utilization -file [file join $output_dir utilization_post_route.rpt]
report_timing_summary -delay_type max -max_paths 20 -report_unconstrained -file [file join $output_dir timing_summary.rpt]
report_clock_utilization -file [file join $output_dir clock_utilization.rpt]

set timing_paths [get_timing_paths -delay_type max -max_paths 1 -nworst 1]
set wns [get_property SLACK $timing_paths]
set critical_ns [expr {double($period_ns) - double($wns)}]
set fmax_mhz [expr {1000.0 / $critical_ns}]
set metrics [open [file join $output_dir timing_metrics.json] w]
puts $metrics "{"
puts $metrics "  \"part\": \"$part\", \"constraint_period_ns\": $period_ns,"
puts $metrics "  \"wns_ns\": $wns, \"critical_path_ns\": $critical_ns,"
puts $metrics "  \"estimated_fmax_mhz\": $fmax_mhz"
puts $metrics "}"
close $metrics
puts "IMPLEMENTATION_COMPLETE part=$part period_ns=$period_ns wns_ns=$wns estimated_fmax_mhz=$fmax_mhz"
