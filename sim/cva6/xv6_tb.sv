// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"
module xv6_tb;
  `include "core.svh"
  `include "axi_ram.svh"
  assign kill_reservation = 0;
  integer characters;
  logic [63:0] first_time;

  always @(posedge clk) begin
    if (!rst_n) first_time <= 0;
    else if (req.ar_valid && rsp.ar_ready && req.ar.addr == MtimeAddr)
      first_time <= mtime;
    if (rst_n && writing && buffered && wr_addr == MtimecmpAddr && w.data != '1) begin
      if (!first_time || w.data !== first_time + 1000000)
        $fatal(1, "unexpected first deadline");
      $display("XV6 timer %0d %h %h", cycle, first_time, w.data);
    end
  end

  initial begin
    rst_n = 0;
    if (!HasTimer || Cfg.NrNonIdempotentRules != 3 ||
        !config_pkg::is_inside_nonidempotent_regions(Cfg, Claim) ||
        !config_pkg::is_inside_nonidempotent_regions(Cfg, MtimeAddr) ||
        config_pkg::is_inside_cacheable_regions(Cfg, Claim) ||
        config_pkg::is_inside_cacheable_regions(Cfg, MtimeAddr) ||
        !config_pkg::is_inside_cacheable_regions(Cfg, Boot + Words*8 - 1))
      $fatal(1, "xv6 platform memory attributes");
    $readmemh("ram.hex", ram);
    repeat (8) @(negedge clk);
    $display("XV6 release %h %0d", Boot, Words*8);
    rst_n = 1;
  end

  // Count only acknowledged THR writes. The host checks every byte.
  always @(posedge clk) begin
    if (!rst_n) characters <= 0;
    else if (rsp.b_valid && req.b_ready && aw.addr == Uart && !lcr[7]) begin
      characters <= characters + 1;
      if (characters == 23) begin
        $display("XV6 banner %0d", cycle);
`ifndef CVA6_XV6_DISK
        #1;
        $finish;
`endif
      end
    end
  end
`ifdef CVA6_XV6_DISK
  always @(posedge clk) begin
    if (rst_n && writing && buffered && wr_addr >= Boot + Words*4)
      $fatal(1, "write into reserved disk before audit");
    if (rst_n && cycle > 0 && cycle[15:0] == 0) begin
      $display("XV6 progress %0d", cycle);
      $fflush();
    end
  end
`endif
endmodule
