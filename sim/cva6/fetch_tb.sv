// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"

module fetch_tb;
  `include "core.svh"

  initial begin
    rst_n = 0;
    rsp = '0;
    repeat (8) @(negedge clk);
    rst_n = 1;
    rsp.ar_ready = 1;
    for (int cycle = 1; cycle <= 4096; cycle++) begin
      @(posedge clk);
      if (req.aw_valid !== 0 || req.w_valid !== 0) $fatal(1, "unexpected initial write");
      if (req.ar_valid && rsp.ar_ready) begin
        $display("CVA6 fetch %0d %h %0d %0d", cycle, req.ar.addr, req.ar.len, req.ar.size);
        if (req.ar.addr !== Boot) $fatal(1, "unexpected first fetch");
        $finish;
      end
    end
    $fatal(1, "no fetch");
  end
endmodule
