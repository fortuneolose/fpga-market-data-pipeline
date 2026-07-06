# Out-of-context timing constraint for the reusable processing core.
# Board pin constraints belong in a board-specific MAC/control wrapper.
create_clock -name core_clk -period 4.000 [get_ports clk]
set_clock_uncertainty 0.100 [get_clocks core_clk]

# Reset is asserted asynchronously and released synchronously by the wrapper.
# It is not a timed datapath input to this core.
set_false_path -from [get_ports rst_n]
