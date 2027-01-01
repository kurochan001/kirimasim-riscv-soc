// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"

module hello64_tb;
  `include "core.svh"

  localparam logic [63:0] Console = 64'h1000_0000;
  localparam logic [63:0] Exit = Console + 8;
  localparam int Words = 8192;
  logic [63:0] ram [0:Words-1];
  logic [63:0] read_addr, exit_code;
  logic [7:0] remaining;
  axi_aw_chan_t aw;
  axi_w_chan_t w;
  logic aw_seen, w_seen, exiting, fetched;
  integer cycle;

  initial begin
    rst_n = 0;
    // Check the endpoints against the elaborated configuration, independently
    // of the memory model's own address decoder.
    if (Cfg.XLEN != 64 || $size(ram) != 8192) $fatal(1, "unexpected memory geometry");
    if (config_pkg::is_inside_execute_regions(Cfg, Boot) !== 1 ||
        config_pkg::is_inside_execute_regions(Cfg, Boot + Words * 8 - 1) !== 1 ||
        config_pkg::is_inside_cacheable_regions(Cfg, Boot) !== 1 ||
        config_pkg::is_inside_cacheable_regions(Cfg, Boot + Words * 8 - 1) !== 1)
      $fatal(1, "RAM mapping");
    if (config_pkg::is_inside_execute_regions(Cfg, Console) !== 0 ||
        config_pkg::is_inside_cacheable_regions(Cfg, Console) !== 0 ||
        config_pkg::is_inside_execute_regions(Cfg, Exit) !== 0 ||
        config_pkg::is_inside_cacheable_regions(Cfg, Exit) !== 0)
      $fatal(1, "diagnostic MMIO mapping");
    $display("PMA ram 65536 execute 1 cache 1 diagnostic 0 0");
    $display("CVA6 init");
    $fflush();
    $readmemh("ram.hex", ram);
    $display("CVA6 loaded");
    $fflush();
    repeat (8) @(negedge clk);
    $display("CVA6 release");
    $fflush();
    rst_n = 1;
  end

  // One outstanding read burst and one single-beat write. Each response
  // remains stable until accepted. Address and data can arrive in either order.
  always @(posedge clk) begin
    if (!rst_n) begin
      cycle <= 0;
      rsp <= '0;
      aw_seen <= 0;
      w_seen <= 0;
      exiting <= 0;
      fetched <= 0;
    end else begin
      cycle <= cycle + 1;
      if (cycle >= 4096) $fatal(1, "cycle limit");

      if (!rsp.r_valid) rsp.ar_ready <= 1;
      if (req.ar_valid && rsp.ar_ready) begin
        if (!fetched) begin
          $display("CVA6 fetch %0d %h %0d %0d", cycle + 1, req.ar.addr, req.ar.len, req.ar.size);
          fetched <= 1;
        end
        if (req.ar.addr < Boot || req.ar.addr + (req.ar.len + 1) * 8 > Boot + Words * 8 ||
            req.ar.size !== 3 || req.ar.addr[2:0] !== 0 || req.ar.burst !== 1 ||
            req.ar.lock !== 0) $fatal(1, "unsupported read %h", req.ar.addr);
        read_addr <= req.ar.addr;
        remaining <= req.ar.len;
        rsp.ar_ready <= 0;
        rsp.r_valid <= 1;
        rsp.r.id <= req.ar.id;
        rsp.r.data <= ram[req.ar.addr[15:3]];
        rsp.r.last <= req.ar.len == 0;
      end
      if (rsp.r_valid && req.r_ready) begin
        if (read_addr == Boot + 'h2000)
          $display("CVA6 load %0d %h %h", cycle + 1, read_addr, rsp.r.data);
        if (remaining == 0) begin
          rsp.r_valid <= 0;
          rsp.ar_ready <= 1;
        end else begin
          read_addr <= read_addr + 8;
          remaining <= remaining - 1;
          rsp.r.data <= ram[read_addr[15:3] + 1];
          rsp.r.last <= remaining == 1;
        end
      end

      if (!rsp.b_valid && !aw_seen) rsp.aw_ready <= 1;
      if (!rsp.b_valid && !w_seen) rsp.w_ready <= 1;
      if (req.aw_valid && rsp.aw_ready) begin
        aw <= req.aw;
        aw_seen <= 1;
        rsp.aw_ready <= 0;
      end
      if (req.w_valid && rsp.w_ready) begin
        w <= req.w;
        w_seen <= 1;
        rsp.w_ready <= 0;
      end
      if (aw_seen && w_seen) begin
        if (aw.size !== 3 || aw.len !== 0 || aw.addr[2:0] !== 0 || aw.lock !== 0 ||
            aw.atop !== 0 || w.strb !== 8'hff || w.last !== 1)
          $fatal(1, "unsupported write %h", aw.addr);
        aw_seen <= 0;
        w_seen <= 0;
        rsp.b.id <= aw.id;
        rsp.b_valid <= 1;
        if (aw.addr == Console) begin
          $display("CVA6 char %0d %h", cycle + 1, w.data);
        end else if (aw.addr == Exit) begin
          exit_code <= w.data;
          exiting <= 1;
        end else if (aw.addr >= Boot && aw.addr < Boot + Words * 8) begin
          ram[aw.addr[15:3]] <= w.data;
          $display("CVA6 store %0d %h %h", cycle + 1, aw.addr, w.data);
        end else $fatal(1, "unknown write %h", aw.addr);
      end
      if (rsp.b_valid && req.b_ready) begin
        rsp.b_valid <= 0;
        if (exiting) begin
          $display("CVA6 exit %0d %h", cycle + 1, exit_code);
          $fflush();
          $finish;
        end
      end
    end
  end
endmodule
