// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"

module fetch_tb;
  function automatic config_pkg::cva6_cfg_t sim_config();
    config_pkg::cva6_user_cfg_t cfg;
    cfg = cva6_config_pkg::cva6_cfg;
    cfg.FpgaEn = 0;
    return build_config_pkg::build_config(cfg);
  endfunction

  localparam config_pkg::cva6_cfg_t Cfg = sim_config();
  typedef `AXI_AR_CHAN_T(Cfg) axi_ar_chan_t;
  typedef `AXI_AW_CHAN_T(Cfg) axi_aw_chan_t;
  typedef `AXI_W_CHAN_T(Cfg) axi_w_chan_t;
  typedef `AXI_B_CHAN_T(Cfg) axi_b_chan_t;
  typedef `AXI_R_CHAN_T(Cfg) axi_r_chan_t;
  typedef `AXI_REQ_T(Cfg) request_t;
  typedef `AXI_RSP_T(Cfg) response_t;

  localparam logic [63:0] Boot = 64'h8000_0000;
  logic clk, rst_n;
  request_t req;
  response_t rsp;

  cva6_example_axi #(.CVA6Cfg(Cfg)) dut (
    .clk_i(clk), .rst_ni(rst_n), .boot_addr_i(Boot), .hart_id_i('0),
    .irq_i('0), .ipi_i('0), .time_irq_i('0), .time_i('0), .debug_req_i('0),
    .rvfi_probes_o(), .cvxif_req_o(), .cvxif_resp_i('0),
    .noc_req_o(req), .noc_resp_i(rsp), .dcls_alarm_o()
  );

  initial begin
    clk = 0;
    forever #5 clk = ~clk;
  end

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
