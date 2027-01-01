// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`timescale 1ns/1ps
module uart_tb;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg d_req = 0, d_we = 0, uart_rx = 1;
    reg [31:0] d_addr = 0, d_wdata = 0;
    reg [3:0] d_be = 4'hf;
    wire d_gnt, d_valid, d_err, uart_irq, uart_tx;
    wire [31:0] d_rdata;
    soc_bus bus (
        .clk(clk), .rst_n(rst_n), .i_req(1'b0), .i_addr(32'b0),
        .d_req(d_req), .d_we(d_we), .d_addr(d_addr), .d_be(d_be), .d_wdata(d_wdata),
        .d_gnt(d_gnt), .d_valid(d_valid), .d_err(d_err), .d_rdata(d_rdata),
        .uart_rx(uart_rx), .uart_tx(uart_tx), .uart_irq(uart_irq),
        .timer_irq(), .i_gnt(), .i_valid(), .i_err(), .i_rdata(),
        .exit_code(), .putchar(), .stopped(), .cycles()
    );
    localparam DATA = 32'h20020, STATUS = 32'h20024, CONTROL = 32'h20028;

    task automatic access(input bit wr, input [31:0] addr, value, input bit error);
        begin
            d_req = 1;
            d_we = wr;
            d_addr = addr;
            d_wdata = value;
            @(negedge clk);
            if (d_gnt !== 1 || d_valid !== 1 || d_err !== error ||
                (!wr && !error && d_rdata !== value))
                $fatal(1, "UART access mismatch at %h", addr);
            d_req = 0;
        end
    endtask

    initial begin
        repeat (3) @(negedge clk);
        rst_n = 1;
        access(0, STATUS, 2, 0);
        access(0, DATA, 0, 1);
        d_be = 1;
        access(1, CONTROL, 1, 1);
        d_be = 15;
        access(0, CONTROL, 0, 0);
        access(1, CONTROL, 1, 0);
        // A short glitch must not be accepted as a start bit.
        uart_rx = 0;
        repeat (2) @(negedge clk);
        uart_rx = 1;
        repeat (80) @(negedge clk);
        access(0, STATUS, 2, 0);
        // All zero bits, including the stop bit, cause a framing error.
        uart_rx = 0;
        repeat (80) @(negedge clk);
        uart_rx = 1;
        repeat (8) @(negedge clk);
        access(0, STATUS, 10, 0);
        if (uart_irq !== 0) $fatal(1, "bad frame triggered IRQ");
        access(1, STATUS, 4, 0);
        access(0, STATUS, 10, 0);
        access(1, STATUS, 8, 0);
        access(0, STATUS, 2, 0);
        access(1, DATA, 8'h35, 0);
        if (uart_tx !== 0) $fatal(1, "missing TX start");
        access(1, DATA, 8'haf, 1);
        access(0, STATUS, 0, 0);
        repeat (80) @(negedge clk);
        access(0, STATUS, 2, 0);
        if (uart_tx !== 1) $fatal(1, "TX not idle");
        $display("SOC uart_bus PASS");
        $finish;
    end
endmodule
