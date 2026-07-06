TOPLEVEL_LANG := verilog
SIM ?= icarus

ROOT := $(abspath ..)
VERILOG_SOURCES := $(ROOT)/rtl/udp_market_pipeline.sv
TOPLEVEL := udp_market_pipeline
COCOTB_TEST_MODULES := test_pipeline
COMPILE_ARGS += -g2012
PYTHONPATH := $(ROOT)/python:$(PYTHONPATH)
export PYTHONPATH

include $(shell cocotb-config --makefiles)/Makefile.sim
