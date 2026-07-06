.PHONY: test unit lint wave demo clean

test:
	$(MAKE) -C sim

unit:
	PYTHONPATH=python python -m pytest tests -q

lint:
	verilator --lint-only --timing -Wall -Wno-fatal rtl/udp_market_pipeline.sv

wave:
	$(MAKE) -C sim WAVES=1 COCOTB_TEST_FILTER=directed_pipeline_and_latency

demo:
	PYTHONPATH=python python app/market_monitor.py demo --count 1000

clean:
	$(MAKE) -C sim clean
