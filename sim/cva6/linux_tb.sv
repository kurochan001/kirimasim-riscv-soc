// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"
module linux_tb;
  `include "config.svh"
  localparam logic [63:0] ResetPC = 64'h82100000;
  localparam int Words = 128 * 1024 * 1024 / 8;
  logic [63:0] ram [0:Words-1];
  logic machine_irq, msip;
  integer cycle;

  cva6_example_axi #(.CVA6Cfg(Cfg)) dut (
    .clk_i(clk), .rst_ni(rst_n), .boot_addr_i(ResetPC), .hart_id_i('0),
    .irq_i({supervisor_irq, machine_irq}), .ipi_i(msip), .time_irq_i(timer_irq),
    .time_i(mtime), .debug_req_i('0), .rvfi_probes_o(), .cvxif_req_o(),
    .cvxif_resp_i('{compressed_ready: 1'b1, issue_ready: 1'b1,
                    register_ready: 1'b1, default: '0}),
    .noc_req_o(req), .noc_resp_i(rsp), .dcls_alarm_o()
  );
  `include "linux_bus.svh"

  initial begin
    clk = 0;
    forever #5 clk = ~clk;
  end

  initial begin
    rst_n = 0;
    $display("RV64 loading");
    $fflush();
    $readmemh("ram.hex", ram);
    repeat (8) @(negedge clk);
    $display("RV64 reset %h", ResetPC);
    $fflush();
    rst_n = 1;
  end
endmodule
