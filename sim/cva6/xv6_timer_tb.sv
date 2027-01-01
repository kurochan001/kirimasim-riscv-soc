// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"
module xv6_timer_tb;
  `include "core.svh"
  `include "axi_ram.svh"
  assign kill_reservation = 0;

  initial begin
    rst_n = 0;
    $readmemh("ram.hex", ram);
    repeat (8) @(negedge clk);
    rst_n = 1;
  end

  always @(posedge clk) if (rst_n) begin
    if (req.ar_valid && rsp.ar_ready && req.ar.addr == MtimeAddr)
      $display("XV6 sample %0d %h", cycle, mtime);
    if (writing && buffered && wr_addr == MtimecmpAddr)
      $display("XV6 compare %0d %h", cycle, w.data);
    if (rsp.b_valid && req.b_ready && aw.addr == Exit) begin
      if (!enabled || source_priority != 1 || threshold_value != 0 || timer_irq)
        $fatal(1, "unexpected PLIC or timer state");
      $display("XV6 PLIC %0d %0d %0d", enabled, source_priority, threshold_value);
    end
  end
endmodule
