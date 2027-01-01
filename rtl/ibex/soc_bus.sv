// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`timescale 1ns/1ps

// Single-clock, single-cycle response. Both ports see the old word on a collision.
module soc_bus (
    input wire clk, rst_n,
    input wire i_req, d_req, d_we,
    input wire [31:0] i_addr, d_addr, d_wdata,
    input wire [3:0] d_be,
    output wire i_gnt, d_gnt,
    output reg i_valid, d_valid, i_err, d_err,
    output reg [31:0] i_rdata, d_rdata,
    output reg stopped,
    output reg [31:0] exit_code,
    output wire putchar,
    output reg [31:0] cycles
);
    localparam [31:0] BASE = 32'h00100000, LIMIT = 32'h00140000;
    localparam [31:0] CONSOLE = 32'h20000, EXIT = 32'h20004;
    reg [31:0] ram [0:65535];
    wire i_ram = i_addr >= BASE && i_addr < LIMIT && i_addr[1:0] == 0;
    wire d_ram = d_addr >= BASE && d_addr < LIMIT && d_addr[1:0] == 0;
    assign i_gnt = rst_n && !stopped;
    assign d_gnt = rst_n && !stopped;
    assign putchar = d_req && d_gnt && d_we && d_addr == CONSOLE && d_be[0];
    integer lane;

    always @(posedge clk) begin
        if (!rst_n) begin
            i_valid <= 0;
            d_valid <= 0;
            i_err <= 0;
            d_err <= 0;
            cycles <= 0;
            stopped <= 0;
            exit_code <= 0;
        end else begin
            cycles <= cycles + 1;
            i_valid <= i_req && i_gnt;
            d_valid <= d_req && d_gnt;
            i_err <= 0;
            d_err <= 0;
            if (i_req && i_gnt) begin
                if (i_ram) i_rdata <= ram[i_addr[17:2]];
                else i_err <= 1;
            end
            if (d_req && d_gnt) begin
                if (d_ram) begin
                    if (d_we) begin
                        for (lane = 0; lane < 4; lane = lane + 1)
                            if (d_be[lane])
                                ram[d_addr[17:2]][lane*8 +: 8] <= d_wdata[lane*8 +: 8];
                    end else d_rdata <= ram[d_addr[17:2]];
                end else if (d_we) begin
                    case (d_addr)
                        CONSOLE: d_err <= !d_be[0];
                        EXIT: begin
                            if (d_be == 4'hf) begin
                                exit_code <= d_wdata;
                                stopped <= 1;
                            end else d_err <= 1;
                        end
                        default: d_err <= 1;
                    endcase
                end else begin
                    case (d_addr)
                        32'h20008: d_rdata <= cycles;
                        32'h2000c: d_rdata <= 1;
                        default: d_err <= 1;
                    endcase
                end
            end
        end
    end
endmodule
