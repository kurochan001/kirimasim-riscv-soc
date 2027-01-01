// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`timescale 1ns/1ps

// Drive requests at falling edges, sample each response before the next rising edge.
module bus_tb;
    reg clk = 0, rst_n = 0, i_req = 0, d_req = 0, d_we = 0;
    reg [31:0] i_addr = 0, d_addr = 0, d_wdata = 0;
    reg [3:0] d_be = 0;
    wire i_gnt, i_valid, i_err, d_gnt, d_valid, d_err, stopped, putchar, timer_irq;
    wire [31:0] i_rdata, d_rdata, cycles, exit_code;
    wire uart_rx = 1;
    wire uart_tx, uart_irq;
    soc_bus bus (.*);
    always #5 clk = ~clk;

    initial begin
        repeat (2) @(negedge clk);
        rst_n = 1;
        d_req = 1;
        d_we = 1;
        d_addr = 32'h00100000;
        d_be = 4'hf;
        d_wdata = 32'h44332211;
        @(negedge clk);
        if ({i_valid,d_valid,d_err} !== 3'b010) $fatal(1, "initial store");
        d_addr = 32'h0013fffc;
        d_wdata = 32'h89abcdef;
        i_req = 1;
        i_addr = 32'h00100000;
        @(negedge clk);
        if ({i_valid,d_valid,i_err,d_err} !== 4'b1100 ||
            i_rdata !== 32'h44332211) $fatal(1, "first concurrent fetch");
        i_addr = 32'h0013fffc;
        d_addr = 32'h00100000;
        d_be = 4'b0010;
        d_wdata = 32'h5555aa55;
        @(negedge clk);
        if ({i_valid,d_valid,i_err,d_err} !== 4'b1100 ||
            i_rdata !== 32'h89abcdef) $fatal(1, "back-to-back fetch");
        i_addr = 32'h00100000;
        d_we = 0;
        d_be = 4'hf;
        @(negedge clk);
        if ({i_valid,d_valid,i_err,d_err} !== 4'b1100 ||
            d_rdata !== 32'h4433aa11 || i_rdata !== d_rdata)
            $fatal(1, "little-endian byte lanes or shared RAM");
        d_addr = 32'h0013fffc;
        @(negedge clk);
        if ({i_valid,d_valid,i_err,d_err} !== 4'b1100 ||
            d_rdata !== 32'h89abcdef) $fatal(1, "back-to-back load");
        i_addr = 32'h00140000;
        d_addr = 32'h000ffffc;
        @(negedge clk);
        if ({i_valid,d_valid,i_err,d_err} !== 4'b1111) $fatal(1, "out of range");
        i_req = 0;
        d_req = 0;
        @(negedge clk);
        if ({i_valid,d_valid,i_err,d_err} !== 4'b0000) $fatal(1, "extra response");
        i_addr = 32'h00100000;
        d_addr = 32'h20004;
        i_req = 1;
        d_req = 1;
        d_we = 1;
        d_wdata = 7;
        @(negedge clk);
        if ({i_valid,d_valid,i_err,d_err} !== 4'b1100 ||
            i_rdata !== 32'h4433aa11 || exit_code !== 7 ||
            {stopped,i_gnt,d_gnt} !== 3'b100) $fatal(1, "exit responses");
        @(negedge clk);
        if ({i_valid,d_valid,i_gnt,d_gnt} !== 4'b0000)
            $fatal(1, "traffic after exit");
        $display("SOC bus PASS");
        $finish;
    end
endmodule
