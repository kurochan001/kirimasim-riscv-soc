// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"
module firmware_tb;
  `include "core.svh"
  `include "axi_ram.svh"
  assign kill_reservation = 0;

  initial begin
    rst_n = 0;
    $readmemh("ram.hex", ram);
    repeat (8) @(negedge clk);
    rst_n = 1;
  end
endmodule
