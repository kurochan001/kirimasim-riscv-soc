// Copyright (c) 2026 The kirimasim-bench Authors
// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// Core wiring and behavioral clock gate adapted from W2 (rtl/ibex/sources.toml).
`timescale 1ns/1ps
module BUFGCE(input wire I, input wire CE, output wire O);
    assign O = I & CE;
endmodule

module soc_tb;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    wire i_req, i_gnt, i_valid, i_err, d_req, d_gnt, d_valid, d_err, d_we;
    wire [31:0] i_addr, d_addr, d_wdata, i_rdata, d_rdata, cycles, exit_code;
    wire [3:0] d_be;
    wire stopped, putchar, timer_irq;
    reg uart_rx = 1;
    wire uart_tx, uart_irq;
    reg mask_timer;
    reg [31:0] progress_addr;
    wire irq_to_core = timer_irq && !mask_timer;
`ifdef SOC_VERIFY
    `include "verification.svh"
    soc_bus bus (.d_valid(bus_d_valid), .*);
`else
    soc_bus bus (.*);
`endif

    ibex_core #(
        .RV32M(0), .PMPEnable(1'b0), .ICache(1'b0), .BranchPredictor(1'b0),
        .DbgTriggerEn(1'b0), .WritebackStage(1'b0)
    ) core (
        .clk_i(clk), .rst_ni(rst_n), .test_en_i(1'b0),
        .hart_id_i(32'b0), .boot_addr_i(32'h00100000),
        .instr_req_o(i_req), .instr_gnt_i(i_gnt), .instr_rvalid_i(i_valid),
        .instr_addr_o(i_addr), .instr_rdata_i(i_rdata), .instr_err_i(i_err),
        .data_req_o(d_req), .data_gnt_i(d_gnt), .data_rvalid_i(d_valid),
        .data_addr_o(d_addr), .data_rdata_i(d_rdata), .data_err_i(d_err),
        .data_we_o(d_we), .data_be_o(d_be), .data_wdata_o(d_wdata),
        .irq_software_i(1'b0), .irq_timer_i(irq_to_core), .irq_external_i(uart_irq),
        .irq_fast_i(15'b0), .irq_nm_i(1'b0), .debug_req_i(1'b0),
        .fetch_enable_i(1'b1), .alert_minor_o(), .alert_major_o(), .core_sleep_o()
    );

    reg [31:0] limit;
    initial begin
        mask_timer = $test$plusargs("mask_timer");
        if (!$value$plusargs("progress=%h", progress_addr)) progress_addr = 32'hffffffff;
        if (!$value$plusargs("cycles=%d", limit)) limit = 2048;
        $readmemh("ram.hex", bus.ram);
        repeat (4) @(negedge clk);
        rst_n = 1;
    end

    `include "uart_driver.svh"

    // Sample the handshake independently of the RAM and MMIO implementation.
    reg prev_i = 0, prev_d = 0, prev_exit = 0;
    reg prev_irq = 0, time_read = 0;
    integer i_count = 0, d_count = 0;
    always @(posedge clk) begin
        if (rst_n) begin
            if (i_valid !== prev_i || d_valid !== prev_d || stopped !== prev_exit ||
                i_err !== 0 || d_err !== 0 ||
                (stopped && (i_gnt !== 0 || d_gnt !== 0))) begin
                $display("SOC fault %0d i=%b/%b d=%b/%b errors=%b%b", cycles,
                         i_valid, prev_i, d_valid, prev_d, i_err, d_err);
`ifdef SOC_VERIFY
                // Let the concurrent assertion action block report the same edge.
                #1;
`endif
                $finish;
            end
            prev_i <= i_req && i_gnt;
            prev_d <= d_req && d_gnt;
            prev_exit <= d_req && d_gnt && d_we && d_addr == 32'h20004;
            prev_irq <= timer_irq;
            time_read <= d_req && d_gnt && !d_we && d_addr >= 32'h20010 && d_addr <= 32'h2001c;
            if (time_read) $display("SOC time %0d %h", cycles, d_rdata);
            if (timer_irq !== prev_irq)
                $display("SOC irq %0d %b %h %h", cycles, timer_irq, bus.mtime, bus.mtimecmp);
            if (core.csr_restore_mret_id) $display("SOC mret %0d", cycles);
            if (i_req && i_gnt) begin
                if (i_count == 0) $display("SOC fetch %h", i_addr);
                i_count <= i_count + 1;
            end
            if (i_valid && i_count == 1) $display("SOC word %h", i_rdata);
            if (d_req && d_gnt) begin
                d_count <= d_count + 1;
                if (d_we && d_addr == progress_addr)
                    $display("SOC count %0d %h", cycles, d_wdata);
                if (d_addr < 32'h00100000)
                    $display("SOC io %0d %b %h %h %h", cycles, d_we, d_addr, d_wdata, d_be);
            end
            if (mask_timer && timer_irq && !prev_irq)
                $display("SOC masked %0d %b", cycles, irq_to_core);
            if (putchar) $display("SOC char %h", d_wdata[7:0]);
            // With WritebackStage disabled, pc_wb is tied low. Count only retired ID PCs.
            if (core.perf_instr_ret_wb)
                $display("SOC retire %0d %h %0d", cycles, core.pc_id, core.priv_mode_id);
            if (core.csr_save_cause)
                $display("SOC trap %0d %h", cycles, core.exc_cause);
            if (stopped) begin
                $display("SOC exit %0d %h %0d %0d", cycles, exit_code, i_count, d_count);
`ifdef SOC_VERIFY
                #1;
                report_verification();
`endif
                $finish;
            end else if (cycles >= limit) begin
                $display("SOC limit %0d", cycles);
                $finish;
            end
        end
    end
endmodule
