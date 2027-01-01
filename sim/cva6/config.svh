// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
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
