// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"
module memory_tb;
  `include "core.svh"
  `include "axi_ram.svh"

  integer reservations;
  initial begin
    rst_n = 0;
    $readmemh("ram.hex", ram);
    repeat (8) @(negedge clk);
    rst_n = 1;
  end

  // Revoke only the second LR's reservation, before the matching SC.
  always @(posedge clk) begin
    if (!rst_n) begin
      reservations <= 0;
      kill_reservation <= 0;
    end else begin
      kill_reservation <= 0;
      if (req.ar_valid && rsp.ar_ready && req.ar.lock) begin
        reservations <= reservations + 1;
        kill_reservation <= reservations == 1;
      end
    end
  end
endmodule
