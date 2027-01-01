// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
  `include "config.svh"

  cva6_example_axi #(.CVA6Cfg(Cfg)) dut (
    .clk_i(clk), .rst_ni(rst_n), .boot_addr_i(Boot), .hart_id_i('0),
    .irq_i({supervisor_irq, 1'b0}), .ipi_i('0), .time_irq_i(timer_irq), .time_i(mtime), .debug_req_i('0),
    // No coprocessor. Complete CV-X-IF handshakes and reject each offload.
    .rvfi_probes_o(), .cvxif_req_o(),
    .cvxif_resp_i('{compressed_ready: 1'b1, issue_ready: 1'b1,
                    register_ready: 1'b1, default: '0}),
    .noc_req_o(req), .noc_resp_i(rsp), .dcls_alarm_o()
  );

  initial begin
    clk = 0;
    forever #5 clk = ~clk;
  end
