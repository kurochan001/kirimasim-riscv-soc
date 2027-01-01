// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`timescale 1ns/1ps

// Fixed 8N1, eight system clocks per bit. RX holds one unread byte.
// An overrun keeps the old byte and discards the newly received one.
module soc_uart (
    input wire clk, rst_n,
    input wire rx,
    output wire tx, irq,
    input wire read_data, write_data, write_status, write_control,
    input wire [31:0] wdata,
    output reg [7:0] data,
    output wire [3:0] status,
    output reg enabled
);
    reg [9:0] tx_shift;
    reg [3:0] tx_bits, rx_bit;
    reg [2:0] tx_ticks, rx_ticks;
    reg [7:0] rx_shift;
    reg receiving, full, overrun, framing;
    wire ready = tx_bits == 0;
    assign tx = tx_shift[0];
    assign irq = enabled && full;
    assign status = {framing, overrun, ready, full};

    always @(posedge clk) begin
        if (!rst_n) begin
            tx_bits <= 0;
            tx_shift <= 10'h3ff;
            receiving <= 0;
            full <= 0;
            overrun <= 0;
            framing <= 0;
            enabled <= 0;
            data <= 0;
        end else begin
            if (write_control) enabled <= wdata[0];
            if (read_data) full <= 0;
            if (write_status && wdata[2]) overrun <= 0;
            if (write_status && wdata[3]) framing <= 0;

            if (write_data && ready) begin
                tx_shift <= {1'b1, wdata[7:0], 1'b0};
                tx_bits <= 10;
                tx_ticks <= 7;
            end else if (!ready) begin
                if (tx_ticks == 0) begin
                    tx_shift <= {1'b1, tx_shift[9:1]};
                    tx_bits <= tx_bits - 1;
                    tx_ticks <= 7;
                end else tx_ticks <= tx_ticks - 1;
            end

            if (!receiving) begin
                if (!rx) begin
                    receiving <= 1;
                    rx_ticks <= 3;
                    rx_bit <= 0;
                end
            end else if (rx_ticks != 0) begin
                rx_ticks <= rx_ticks - 1;
            end else begin
                rx_ticks <= 7;
                rx_bit <= rx_bit + 1;
                if (rx_bit == 0) begin
                    if (rx) receiving <= 0;
                end else if (rx_bit <= 8) begin
                    rx_shift <= {rx, rx_shift[7:1]};
                end else begin
                    receiving <= 0;
                    if (!rx) framing <= 1;
                    else if (full && !read_data) overrun <= 1;
                    else begin
                        data <= rx_shift;
                        full <= 1;
                    end
                end
            end
        end
    end
endmodule
