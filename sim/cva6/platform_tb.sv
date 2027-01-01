// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"
module platform_tb;
  `include "core.svh"
  `include "axi_ram.svh"
  assign kill_reservation = 0;
  logic fetched;

  initial begin
    rst_n = 0;
    if (!HasTimer || Cfg.NrNonIdempotentRules != 3 ||
        !config_pkg::is_inside_nonidempotent_regions(Cfg, Claim) ||
        !config_pkg::is_inside_nonidempotent_regions(Cfg, MtimeAddr) ||
        config_pkg::is_inside_cacheable_regions(Cfg, Claim) ||
        config_pkg::is_inside_cacheable_regions(Cfg, MtimeAddr))
      $fatal(1, "platform memory attributes");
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

  always @(posedge clk) begin
    if (!rst_n) fetched <= 0;
    else begin
      if (req.ar_valid && rsp.ar_ready && !fetched) begin
        $display("CVA6 fetch %0d %h %0d %0d", cycle + 1, req.ar.addr, req.ar.len, req.ar.size);
        fetched <= 1;
      end
      if (writing && buffered && wr_addr == Boot + 'h2000)
        $display("CVA6 store %0d %h %h", cycle + 1, wr_addr, w.data);
      if (rsp.r_valid && req.r_ready && rd_addr == Boot + 'h2000)
        $display("CVA6 load %0d %h %h", cycle + 1, rd_addr, rsp.r.data);
    end
  end
endmodule
