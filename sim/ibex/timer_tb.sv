// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`timescale 1ns/1ps
module timer_tb;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg d_req = 0, d_we = 0;
    reg [31:0] d_addr = 0, d_wdata = 0;
    reg [3:0] d_be = 4'hf;
    wire d_gnt, d_valid, d_err, timer_irq;
    wire [31:0] d_rdata;
    soc_bus bus (
        .clk(clk), .rst_n(rst_n), .i_req(1'b0), .i_addr(32'b0),
        .d_req(d_req), .d_we(d_we), .d_addr(d_addr), .d_be(d_be), .d_wdata(d_wdata),
        .d_gnt(d_gnt), .d_valid(d_valid), .d_err(d_err), .d_rdata(d_rdata),
        .uart_rx(1'b1), .uart_tx(), .uart_irq(),
        .timer_irq(timer_irq), .i_gnt(), .i_valid(), .i_err(), .i_rdata(),
        .exit_code(), .putchar(), .stopped(), .cycles()
    );

    task automatic access(input bit write_en, input [31:0] addr, value, input bit irq);
        begin
            d_req = 1;
            d_we = write_en;
            d_addr = addr;
            d_wdata = value;
            @(negedge clk);
            if ({d_gnt,d_valid,d_err} !== 3'b110 || timer_irq !== irq ||
                (!write_en && d_rdata !== value))
                $fatal(1, "timer access mismatch at %h", addr);
        end
    endtask

    initial begin
        repeat (2) @(negedge clk);
        rst_n = 1;
        access(0, 'h20018, 'hffffffff, 0);
        access(0, 'h2001c, 'hffffffff, 0);
        // Compare just beyond a low-word wrap and observe T-1, T and T+1.
        access(1, 'h20018, 'hffffffff, 0);
        access(1, 'h2001c, 1, 0);
        access(1, 'h20018, 1, 0);
        access(1, 'h20010, 'hfffffffe, 0);
        access(0, 'h20010, 'hfffffffe, 0);
        access(0, 'h20010, 'hffffffff, 0);
        access(0, 'h20014, 1, 1);
        access(0, 'h20010, 1, 1);
        access(1, 'h20018, 'hffffffff, 0);
        access(1, 'h2001c, 2, 0);
        access(1, 'h20018, 0, 0);
        // Moving from 2:0 to 1:100 without the low-word guard would assert early.
        access(1, 'h20018, 'hffffffff, 0);
        access(1, 'h2001c, 1, 0);
        access(1, 'h20018, 100, 0);
        access(0, 'h20018, 100, 0);
        access(0, 'h2001c, 1, 0);
        $display("SOC timer_bus PASS");
        $finish;
    end
endmodule
