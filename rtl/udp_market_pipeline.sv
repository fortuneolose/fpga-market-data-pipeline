`timescale 1ns/1ps

module udp_market_pipeline #(
    parameter logic [15:0] DEFAULT_UDP_PORT = 16'd18000
) (
    input  logic         clk,
    input  logic         rst_n,

    input  logic [63:0]  s_axis_tdata,
    input  logic [7:0]   s_axis_tkeep,
    input  logic         s_axis_tvalid,
    output logic         s_axis_tready,
    input  logic         s_axis_tlast,

    input  logic [63:0]  cfg_symbol,
    input  logic [63:0]  cfg_notional_threshold,
    input  logic [15:0]  cfg_udp_dst_port,

    output logic         m_decision_valid,
    input  logic         m_decision_ready,
    output logic         m_decision,
    output logic         m_symbol_match,
    output logic [31:0]  m_sequence,
    output logic [63:0]  m_symbol,
    output logic [31:0]  m_price,
    output logic [31:0]  m_quantity,
    output logic [63:0]  m_notional,
    output logic [31:0]  m_latency_cycles,

    output logic [31:0]  stat_packets,
    output logic [31:0]  stat_malformed_packets,
    output logic [31:0]  stat_messages,
    output logic [31:0]  stat_decisions
);

    function automatic [3:0] keep_count(input logic [7:0] keep);
        integer k;
        begin
            keep_count = 4'd0;
            for (k = 0; k < 8; k = k + 1)
                keep_count = keep_count + {3'd0, keep[k]};
        end
    endfunction

    function automatic logic keep_is_contiguous(input logic [7:0] keep);
        begin
            case (keep)
                8'h01, 8'h03, 8'h07, 8'h0f,
                8'h1f, 8'h3f, 8'h7f, 8'hff:
                    keep_is_contiguous = 1'b1;
                default:
                    keep_is_contiguous = 1'b0;
            endcase
        end
    endfunction

    function automatic logic ipv4_checksum_ok(input logic [19:0] sum);
        logic [16:0] fold1;
        logic [15:0] fold2;
        begin
            fold1 = {1'b0, sum[15:0]} + {13'd0, sum[19:16]};
            fold2 = fold1[15:0] + {15'd0, fold1[16]};
            ipv4_checksum_ok = (fold2 == 16'hffff);
        end
    endfunction

    logic [31:0] cycle_counter;
    logic        in_packet;
    logic [15:0] byte_count;
    logic [15:0] packet_length;
    logic [31:0] packet_arrival_cycle;
    logic        packet_format_error;
    logic [19:0] ip_checksum_sum;

    logic [15:0] p_ethertype;
    logic [7:0]  p_ip_version_ihl;
    logic [15:0] p_ip_total_length;
    logic [15:0] p_ip_flags_fragment;
    logic [7:0]  p_ip_protocol;
    logic [15:0] p_udp_dst_port;
    logic [15:0] p_udp_length;
    logic [15:0] p_udp_checksum;
    logic [15:0] p_magic;
    logic [7:0]  p_version;
    logic [7:0]  p_message_type;
    logic [31:0] p_sequence;
    logic [63:0] p_symbol;
    logic [31:0] p_price;
    logic [31:0] p_quantity;

    logic        finalize_pending;
    logic        parser_meta_valid;
    logic        parser_meta_ready;
    logic        parser_good;
`ifdef ENABLE_SVA
    logic        parser_push;
`endif
    logic [19:0] beat_ip_checksum_sum;

    integer lane;
    integer checksum_lane;

    always_comb begin
        beat_ip_checksum_sum = 20'd0;
        for (checksum_lane = 0; checksum_lane < 7; checksum_lane = checksum_lane + 2) begin
            if (((byte_count + 16'(checksum_lane)) >= 14) &&
                ((byte_count + 16'(checksum_lane)) <= 32) &&
                s_axis_tkeep[checksum_lane] &&
                s_axis_tkeep[checksum_lane + 1]) begin
                beat_ip_checksum_sum =
                    beat_ip_checksum_sum + {4'd0,
                     s_axis_tdata[checksum_lane*8 +: 8],
                     s_axis_tdata[(checksum_lane+1)*8 +: 8]};
            end
        end
    end

    wire [15:0] selected_udp_port =
        (cfg_udp_dst_port == 16'd0) ? DEFAULT_UDP_PORT : cfg_udp_dst_port;

    always_comb begin
        parser_good =
            !packet_format_error &&
            (packet_length       == 16'd66) &&
            (p_ethertype         == 16'h0800) &&
            (p_ip_version_ihl    == 8'h45) &&
            (p_ip_total_length   == 16'd52) &&
            ((p_ip_flags_fragment & 16'h3fff) == 16'd0) &&
            (p_ip_protocol       == 8'd17) &&
            ipv4_checksum_ok(ip_checksum_sum) &&
            (p_udp_dst_port      == selected_udp_port) &&
            (p_udp_length        == 16'd32) &&
            ((p_udp_checksum     == 16'd0)) &&
            (p_magic             == 16'h4d44) &&
            (p_version           == 8'd1) &&
            (p_message_type      == 8'd1);
    end

    /*
     * The parser intentionally inserts a finalize cycle after tlast. This makes
     * every captured field available as a stable metadata transaction and keeps
     * the byte-stream parser independent from downstream backpressure.
     */
    assign s_axis_tready = !finalize_pending && !parser_meta_valid;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            cycle_counter          <= 32'd0;
            in_packet              <= 1'b0;
            byte_count             <= 16'd0;
            packet_length          <= 16'd0;
            packet_arrival_cycle   <= 32'd0;
            packet_format_error    <= 1'b0;
            ip_checksum_sum        <= 20'd0;
            p_ethertype            <= 16'd0;
            p_ip_version_ihl       <= 8'd0;
            p_ip_total_length      <= 16'd0;
            p_ip_flags_fragment    <= 16'd0;
            p_ip_protocol          <= 8'd0;
            p_udp_dst_port         <= 16'd0;
            p_udp_length           <= 16'd0;
            p_udp_checksum         <= 16'd0;
            p_magic                <= 16'd0;
            p_version              <= 8'd0;
            p_message_type         <= 8'd0;
            p_sequence             <= 32'd0;
            p_symbol               <= 64'd0;
            p_price                <= 32'd0;
            p_quantity             <= 32'd0;
            finalize_pending       <= 1'b0;
            parser_meta_valid      <= 1'b0;
            stat_packets           <= 32'd0;
        end else begin
            cycle_counter <= cycle_counter + 1'b1;

            if (parser_meta_valid && parser_meta_ready)
                parser_meta_valid <= 1'b0;

            if (finalize_pending && !parser_meta_valid) begin
                finalize_pending  <= 1'b0;
                parser_meta_valid <= 1'b1;
            end

            if (s_axis_tvalid && s_axis_tready) begin
                if (!in_packet) begin
                    packet_arrival_cycle <= cycle_counter;
                    packet_format_error  <=
                        !keep_is_contiguous(s_axis_tkeep) ||
                        (s_axis_tkeep == 8'd0) ||
                        (!s_axis_tlast && (s_axis_tkeep != 8'hff));
                    ip_checksum_sum     <= beat_ip_checksum_sum;
                    p_ethertype         <= 16'd0;
                    p_ip_version_ihl    <= 8'd0;
                    p_ip_total_length   <= 16'd0;
                    p_ip_flags_fragment <= 16'd0;
                    p_ip_protocol       <= 8'd0;
                    p_udp_dst_port      <= 16'd0;
                    p_udp_length        <= 16'd0;
                    p_udp_checksum      <= 16'd0;
                    p_magic             <= 16'd0;
                    p_version           <= 8'd0;
                    p_message_type      <= 8'd0;
                    p_sequence          <= 32'd0;
                    p_symbol            <= 64'd0;
                    p_price             <= 32'd0;
                    p_quantity          <= 32'd0;
                end else begin
                    packet_format_error <=
                        packet_format_error ||
                        !keep_is_contiguous(s_axis_tkeep) ||
                        (s_axis_tkeep == 8'd0) ||
                        (!s_axis_tlast && (s_axis_tkeep != 8'hff));
                    ip_checksum_sum <= ip_checksum_sum + beat_ip_checksum_sum;
                end

                for (lane = 0; lane < 8; lane = lane + 1) begin
                    if (s_axis_tkeep[lane]) begin
                        case (byte_count + 16'(lane))
                            12: p_ethertype[15:8]      <= s_axis_tdata[lane*8 +: 8];
                            13: p_ethertype[7:0]       <= s_axis_tdata[lane*8 +: 8];
                            14: p_ip_version_ihl       <= s_axis_tdata[lane*8 +: 8];
                            16: p_ip_total_length[15:8]<= s_axis_tdata[lane*8 +: 8];
                            17: p_ip_total_length[7:0] <= s_axis_tdata[lane*8 +: 8];
                            20: p_ip_flags_fragment[15:8] <= s_axis_tdata[lane*8 +: 8];
                            21: p_ip_flags_fragment[7:0]  <= s_axis_tdata[lane*8 +: 8];
                            23: p_ip_protocol          <= s_axis_tdata[lane*8 +: 8];
                            36: p_udp_dst_port[15:8]   <= s_axis_tdata[lane*8 +: 8];
                            37: p_udp_dst_port[7:0]    <= s_axis_tdata[lane*8 +: 8];
                            38: p_udp_length[15:8]     <= s_axis_tdata[lane*8 +: 8];
                            39: p_udp_length[7:0]      <= s_axis_tdata[lane*8 +: 8];
                            40: p_udp_checksum[15:8]   <= s_axis_tdata[lane*8 +: 8];
                            41: p_udp_checksum[7:0]    <= s_axis_tdata[lane*8 +: 8];
                            42: p_magic[15:8]          <= s_axis_tdata[lane*8 +: 8];
                            43: p_magic[7:0]           <= s_axis_tdata[lane*8 +: 8];
                            44: p_version              <= s_axis_tdata[lane*8 +: 8];
                            45: p_message_type         <= s_axis_tdata[lane*8 +: 8];
                            46: p_sequence[31:24]      <= s_axis_tdata[lane*8 +: 8];
                            47: p_sequence[23:16]      <= s_axis_tdata[lane*8 +: 8];
                            48: p_sequence[15:8]       <= s_axis_tdata[lane*8 +: 8];
                            49: p_sequence[7:0]        <= s_axis_tdata[lane*8 +: 8];
                            50: p_symbol[63:56]        <= s_axis_tdata[lane*8 +: 8];
                            51: p_symbol[55:48]        <= s_axis_tdata[lane*8 +: 8];
                            52: p_symbol[47:40]        <= s_axis_tdata[lane*8 +: 8];
                            53: p_symbol[39:32]        <= s_axis_tdata[lane*8 +: 8];
                            54: p_symbol[31:24]        <= s_axis_tdata[lane*8 +: 8];
                            55: p_symbol[23:16]        <= s_axis_tdata[lane*8 +: 8];
                            56: p_symbol[15:8]         <= s_axis_tdata[lane*8 +: 8];
                            57: p_symbol[7:0]          <= s_axis_tdata[lane*8 +: 8];
                            58: p_price[31:24]         <= s_axis_tdata[lane*8 +: 8];
                            59: p_price[23:16]         <= s_axis_tdata[lane*8 +: 8];
                            60: p_price[15:8]          <= s_axis_tdata[lane*8 +: 8];
                            61: p_price[7:0]           <= s_axis_tdata[lane*8 +: 8];
                            62: p_quantity[31:24]      <= s_axis_tdata[lane*8 +: 8];
                            63: p_quantity[23:16]      <= s_axis_tdata[lane*8 +: 8];
                            64: p_quantity[15:8]       <= s_axis_tdata[lane*8 +: 8];
                            65: p_quantity[7:0]        <= s_axis_tdata[lane*8 +: 8];
                            default: begin end
                        endcase
                    end
                end

                if (s_axis_tlast) begin
                    packet_length    <= byte_count + {12'd0, keep_count(s_axis_tkeep)};
                    byte_count       <= 16'd0;
                    in_packet        <= 1'b0;
                    finalize_pending <= 1'b1;
                    stat_packets     <= stat_packets + 1'b1;
                end else begin
                    byte_count <= byte_count + {12'd0, keep_count(s_axis_tkeep)};
                    in_packet  <= 1'b1;
                end
            end
        end
    end

    /*
     * Five elastic stages:
     *   v0 decode/config snapshot
     *   v1 symbol comparison
     *   v2 operand isolation
     *   v3 32x32 multiplication
     *   v4 threshold decision/output
     */
    logic v0, v1, v2, v3, v4;
    logic r0, r1, r2, r3, r4;

    logic [31:0] seq0, seq1, seq2, seq3, seq4;
    logic [63:0] sym0, sym1, sym2, sym3, sym4;
    logic [31:0] price0, price1, price2, price3, price4;
    logic [31:0] qty0, qty1, qty2, qty3, qty4;
    logic [31:0] arrival0, arrival1, arrival2, arrival3;
    logic [63:0] threshold0, threshold1, threshold2, threshold3;
    logic [63:0] cfg_symbol0;
    logic match1, match2, match3, match4;
    logic [63:0] product3, product4;
    logic decision4;
    logic [31:0] latency4;

    always_comb begin
        r4 = !v4 || m_decision_ready;
        r3 = !v3 || r4;
        r2 = !v2 || r3;
        r1 = !v1 || r2;
        r0 = !v0 || r1;
    end

    assign parser_meta_ready = r0;
`ifdef ENABLE_SVA
    assign parser_push       = parser_meta_valid && parser_meta_ready && parser_good;
`endif

    assign m_decision_valid  = v4;
    assign m_decision        = decision4;
    assign m_symbol_match    = match4;
    assign m_sequence        = seq4;
    assign m_symbol          = sym4;
    assign m_price           = price4;
    assign m_quantity        = qty4;
    assign m_notional        = product4;
    assign m_latency_cycles  = latency4;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            v0                     <= 1'b0;
            v1                     <= 1'b0;
            v2                     <= 1'b0;
            v3                     <= 1'b0;
            v4                     <= 1'b0;
            stat_malformed_packets <= 32'd0;
            stat_messages          <= 32'd0;
            stat_decisions         <= 32'd0;
        end else begin
            if (parser_meta_valid && parser_meta_ready) begin
                if (parser_good)
                    stat_messages <= stat_messages + 1'b1;
                else
                    stat_malformed_packets <= stat_malformed_packets + 1'b1;
            end

            if (m_decision_valid && m_decision_ready && m_decision)
                stat_decisions <= stat_decisions + 1'b1;

            if (r0) begin
                v0 <= parser_meta_valid && parser_good;
                if (parser_meta_valid && parser_good) begin
                    seq0         <= p_sequence;
                    sym0         <= p_symbol;
                    price0       <= p_price;
                    qty0         <= p_quantity;
                    arrival0     <= packet_arrival_cycle;
                    threshold0   <= cfg_notional_threshold;
                    cfg_symbol0  <= cfg_symbol;
                end
            end

            if (r1) begin
                v1 <= v0;
                if (v0) begin
                    seq1       <= seq0;
                    sym1       <= sym0;
                    price1     <= price0;
                    qty1       <= qty0;
                    arrival1   <= arrival0;
                    threshold1 <= threshold0;
                    match1     <= (sym0 == cfg_symbol0);
                end
            end

            if (r2) begin
                v2 <= v1;
                if (v1) begin
                    seq2       <= seq1;
                    sym2       <= sym1;
                    price2     <= price1;
                    qty2       <= qty1;
                    arrival2   <= arrival1;
                    threshold2 <= threshold1;
                    match2     <= match1;
                end
            end

            if (r3) begin
                v3 <= v2;
                if (v2) begin
                    seq3       <= seq2;
                    sym3       <= sym2;
                    price3     <= price2;
                    qty3       <= qty2;
                    arrival3   <= arrival2;
                    threshold3 <= threshold2;
                    match3     <= match2;
                    product3   <= price2 * qty2;
                end
            end

            if (r4) begin
                v4 <= v3;
                if (v3) begin
                    seq4       <= seq3;
                    sym4       <= sym3;
                    price4     <= price3;
                    qty4       <= qty3;
                    match4     <= match3;
                    product4   <= product3;
                    decision4  <= match3 && (product3 >= threshold3);
                    latency4   <= cycle_counter - arrival3;
                end
            end
        end
    end

`ifdef ENABLE_SVA
    udp_market_pipeline_sva sva_inst (
        .clk,
        .rst_n,
        .s_axis_tdata,
        .s_axis_tkeep,
        .s_axis_tvalid,
        .s_axis_tready,
        .s_axis_tlast,
        .m_decision_valid,
        .m_decision_ready,
        .m_decision,
        .m_symbol_match,
        .parser_commit(parser_meta_valid && parser_meta_ready),
        .parser_good,
        .parser_push
    );
`endif

endmodule
