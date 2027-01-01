// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// Single-hart test endpoint. Aligned INCR, one address transaction at a time,
// one independent W buffer. Hold both B and R until individually accepted.
localparam logic [63:0] Exit = 64'h1000_0008;
`ifdef CVA6_XV6
localparam int Words = 131072;
`ifdef CVA6_XV6_SHELL
localparam int CycleLimit = 6000000;
`elsif CVA6_XV6_DISK
localparam int CycleLimit = 3000000;
`else
localparam int CycleLimit = 65536;
`endif
localparam bit WordSwap = 1;
`else
localparam int Words = 8192;
localparam int CycleLimit = 8192;
localparam bit WordSwap = 0;
`endif
localparam int AddrMsb = $clog2(Words) + 2;
logic [63:0] ram [0:Words-1];
logic [63:0] rd_addr, wr_addr, reservation_addr;
logic [7:0] rd_left, wr_left;
logic [Cfg.AxiIdWidth-1:0] reservation_id;
logic [2:0] rd_size;
logic reserved, writing, buffered, kill_reservation;
axi_aw_chan_t aw;
axi_w_chan_t w;
integer cycle;

`ifdef CVA6_XV6_SHELL
  `include "xv6_serial.svh"
`elsif CVA6_IO
  `include "io_devices.svh"
`else
  wire io_read = 0, io_aw = 0, io_write = 0;
  wire [2:0] io_ar_size = 0, io_aw_size = 0;
  wire [63:0] io_value = 0;
`endif

function automatic bit valid_range(input logic [63:0] addr, input logic [7:0] len,
                                    input logic [2:0] size);
    logic [63:0] bytes;
    bytes = (64'd1 + len) << size;
    return size <= 3 && addr >= Boot && addr <= Boot + Words*8 - bytes &&
           (addr & ((64'd1 << size)-1)) == 0 && (addr[11:0] + bytes <= 4096);
endfunction

wire idle = !writing && !rsp.r_valid && !rsp.b_valid;
assign rsp.aw_ready = idle && cycle[0];
assign rsp.ar_ready = idle && !cycle[0];
assign rsp.w_ready = !buffered && !rsp.b_valid;

always @(posedge clk) begin
    if (!rst_n) begin
        cycle <= 0;
        mtimecmp <= '1;
        rsp.r_valid <= 0;
        rsp.b_valid <= 0;
        rsp.r <= '0;
        rsp.b <= '0;
        reserved <= 0;
        writing <= 0;
        buffered <= 0;
    end else begin
        cycle <= cycle + 1;
        if (cycle >= CycleLimit) $fatal(1, "AXI cycle limit");
        if (kill_reservation) begin
            reserved <= 0;
            $display("AXI kill %0d", cycle);
        end

        if (req.ar_valid && rsp.ar_ready) begin
            if (io_read) begin
                if (req.ar.size != io_ar_size || req.ar.len || req.ar.lock || req.ar.burst !== 1)
                    $fatal(1, "invalid device read");
            end else if (HasTimer && (req.ar.addr == MtimeAddr || req.ar.addr == MtimecmpAddr)) begin
                if (req.ar.size != 3 || req.ar.len || req.ar.lock || req.ar.burst !== 1)
                    $fatal(1, "invalid mtime read");
            end else if (!valid_range(req.ar.addr, req.ar.len, req.ar.size) || req.ar.burst !== 1 ||
                (req.ar.lock && (req.ar.len != 0 || req.ar.size != 3)))
                $fatal(1, "invalid read %h", req.ar.addr);
            rd_addr <= req.ar.addr;
            rd_size <= req.ar.size;
            rd_left <= req.ar.len;
            rsp.r_valid <= 1;
            rsp.r.id <= req.ar.id;
            rsp.r.last <= req.ar.len == 0;
            if (io_read) rsp.r.data <= io_value;
            else if (HasTimer && req.ar.addr == MtimeAddr) rsp.r.data <= mtime;
            else if (HasTimer && req.ar.addr == MtimecmpAddr) rsp.r.data <= mtimecmp;
            else rsp.r.data <= ram[req.ar.addr[AddrMsb:3]];
            rsp.r.resp <= req.ar.lock ? axi_pkg::RESP_EXOKAY : axi_pkg::RESP_OKAY;
            if (req.ar.lock) begin
                reserved <= 1;
                reservation_addr <= req.ar.addr;
                reservation_id <= req.ar.id;
            end
        end
        if (rsp.r_valid && req.r_ready) begin
            if (rsp.r.last) rsp.r_valid <= 0;
            else begin
                rd_addr <= rd_addr + (64'd1 << rd_size);
                rd_left <= rd_left - 1;
                rsp.r.data <= ram[((rd_addr + (64'd1 << rd_size)) - Boot) >> 3];
                rsp.r.last <= rd_left == 1;
            end
        end

        if (req.aw_valid && rsp.aw_ready) begin
            if (io_aw) begin
                if (req.aw.len || req.aw.size != io_aw_size || req.aw.atop || req.aw.lock)
                    $fatal(1, "invalid device write");
            end else if (req.aw.addr == Exit || (HasTimer && req.aw.addr == MtimecmpAddr)) begin
                if (req.aw.len || req.aw.size != 3 || req.aw.atop || req.aw.lock)
                    $fatal(1, "invalid MMIO write");
            end else if (!valid_range(req.aw.addr, req.aw.len, req.aw.size))
                $fatal(1, "invalid write %h", req.aw.addr);
            if (req.aw.burst !== 1 ||
                ((req.aw.lock || req.aw.atop != 0) && (req.aw.len != 0 ||
                 (req.aw.size != 3 && !(WordSwap && req.aw.size == 2 &&
                                         req.aw.atop == axi_pkg::ATOP_ATOMICSWAP)))) ||
                (req.aw.lock && req.aw.atop != 0)) $fatal(1, "unsupported write attributes");
            aw <= req.aw;
            wr_addr <= req.aw.addr;
            wr_left <= req.aw.len;
            writing <= 1;
        end
        if (req.w_valid && rsp.w_ready) begin
            w <= req.w;
            buffered <= 1;
        end
        if (writing && buffered) begin
            logic [63:0] before_word, after_word;
            logic [7:0] lanes;
            logic success;
            lanes = ((9'd1 << (1 << aw.size)) - 1) << wr_addr[2:0];
            if (w.last !== (wr_left == 0) || (w.strb & ~lanes) !== 0 ||
                ((aw.lock || aw.atop != 0 || wr_addr == Exit || wr_addr == MtimecmpAddr) && w.strb !== lanes))
                $fatal(1, "invalid write lanes or last flag");
            success = reserved && !kill_reservation && reservation_addr == wr_addr &&
                      reservation_id == aw.id;
            before_word = ram[wr_addr[AddrMsb:3]];
            after_word = before_word;
            if (aw.atop != 0) begin
                case (aw.atop)
                    {axi_pkg::ATOP_ATOMICLOAD, axi_pkg::ATOP_LITTLE_END, axi_pkg::ATOP_ADD}:
                        after_word = before_word + w.data;
                    axi_pkg::ATOP_ATOMICSWAP: begin
                        if (aw.size == 3) after_word = w.data;
                        else if (wr_addr[2]) after_word[63:32] = w.data[63:32];
                        else after_word[31:0] = w.data[31:0];
                    end
                    default: $fatal(1, "unsupported ATOP %h", aw.atop);
                endcase
                rsp.r_valid <= 1;
                rsp.r.id <= aw.id;
                rsp.r.data <= before_word;
                rsp.r.last <= 1;
                rsp.r.resp <= axi_pkg::RESP_OKAY;
            end else begin
                for (int lane = 0; lane < 8; lane++)
                    if (w.strb[lane]) after_word[lane*8 +: 8] = w.data[lane*8 +: 8];
            end
            if (aw.lock || reservation_addr[63:3] == wr_addr[63:3]) reserved <= 0;
            if (HasTimer && wr_addr == MtimecmpAddr) mtimecmp <= w.data;
            else if (!io_write && wr_addr != Exit && (!aw.lock || success)) ram[wr_addr[AddrMsb:3]] <= after_word;
            buffered <= 0;
            if (w.last) begin
                writing <= 0;
                rsp.b_valid <= 1;
                rsp.b.id <= aw.id;
                rsp.b.resp <= (aw.lock && success) ? axi_pkg::RESP_EXOKAY : axi_pkg::RESP_OKAY;
            end else begin
                wr_left <= wr_left - 1;
                wr_addr <= wr_addr + (64'd1 << aw.size);
            end
        end
        if (rsp.b_valid && req.b_ready) begin
            rsp.b_valid <= 0;
            if (aw.addr == Exit) begin
`ifdef CVA6_PLATFORM
                $display("CVA6 exit %0d %h", cycle + 1, w.data);
                $fflush();
`else
                $display("CVA6 exit %0d %h", cycle, w.data);
`endif
                #1;
                $finish;
            end
        end
    end
end

// Record only accepted beats. The host reconstructs addresses and expected data.
always @(posedge clk) if (rst_n) begin
    if (req.ar_valid && rsp.ar_ready)
        $display("AXI ar %0d %h %h %0d %0d %b", cycle, req.ar.id, req.ar.addr,
                 req.ar.len, req.ar.size, req.ar.lock);
    if (req.aw_valid && rsp.aw_ready)
        $display("AXI aw %0d %h %h %0d %0d %b %h", cycle, req.aw.id, req.aw.addr,
                 req.aw.len, req.aw.size, req.aw.lock, req.aw.atop);
    if (req.w_valid && rsp.w_ready)
        $display("AXI w %0d %h %h %b", cycle, req.w.data, req.w.strb, req.w.last);
    if (rsp.r_valid && req.r_ready)
        $display("AXI r %0d %h %h %b %h", cycle, rsp.r.id, rsp.r.data, rsp.r.last, rsp.r.resp);
    if (rsp.b_valid && req.b_ready) begin
        $display("AXI b %0d %h %h", cycle, rsp.b.id, rsp.b.resp);
        if (!io_write && aw.addr != Exit && aw.addr != MtimecmpAddr)
            $display("AXI mem %0d %h %h", cycle, aw.addr, ram[aw.addr[AddrMsb:3]]);
    end
end

// Observe transitions at the same edge as the core samples the timer input.
logic last_timer_irq;
always @(posedge clk) begin
    if (!rst_n) last_timer_irq <= 0;
    else begin
        if (timer_irq != last_timer_irq)
            $display("MTIP %0d %b %h %h", cycle, timer_irq, mtime, mtimecmp);
        last_timer_irq <= timer_irq;
    end
end
