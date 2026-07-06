`timescale 1ns/1ps

module udp_market_pipeline_sva (
    input logic        clk,
    input logic        rst_n,
    input logic [63:0] s_axis_tdata,
    input logic [7:0]  s_axis_tkeep,
    input logic        s_axis_tvalid,
    input logic        s_axis_tready,
    input logic        s_axis_tlast,
    input logic        m_decision_valid,
    input logic        m_decision_ready,
    input logic        m_decision,
    input logic        m_symbol_match,
    input logic        parser_commit,
    input logic        parser_good,
    input logic        parser_push
);

    default clocking cb @(posedge clk); endclocking
    // Reset guards are explicit on each property for simulator portability.

    // AXI-stream source contract. Use as an assertion in integration simulation;
    // a formal harness may change this to assume property.
    p_input_stable_while_stalled:
        assert property (disable iff (!rst_n) s_axis_tvalid && !s_axis_tready |=>
                         s_axis_tvalid &&
                         $stable({s_axis_tdata, s_axis_tkeep, s_axis_tlast}));

    p_output_stable_while_stalled:
        assert property (disable iff (!rst_n) m_decision_valid && !m_decision_ready |=>
                         m_decision_valid &&
                         $stable({m_decision, m_symbol_match}));

    p_nonzero_keep:
        assert property (disable iff (!rst_n) s_axis_tvalid && s_axis_tready |-> s_axis_tkeep != 0);

    p_malformed_is_dropped:
        assert property (disable iff (!rst_n) parser_commit && !parser_good |-> !parser_push);

    p_good_is_forwarded:
        assert property (disable iff (!rst_n) parser_commit && parser_good |-> parser_push);

    p_decision_requires_symbol_match:
        assert property (disable iff (!rst_n) m_decision_valid && m_decision |-> m_symbol_match);

endmodule
