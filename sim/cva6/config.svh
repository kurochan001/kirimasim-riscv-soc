// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
  function automatic config_pkg::cva6_cfg_t sim_config();
    config_pkg::cva6_user_cfg_t cfg;
    cfg = cva6_config_pkg::cva6_cfg;
    cfg.FpgaEn = 0;
`ifdef CVA6_PLATFORM
    cfg.NrNonIdempotentRules = 3;
    cfg.NonIdempotentAddrBase = {64'h1000_0000, 64'h0c00_0000, 64'h0200_0000};
    cfg.NonIdempotentLength = {64'h1000, 64'h0400_0000, 64'h1_0000};
`elsif CVA6_TIMER
    cfg.NrNonIdempotentRules = 1;
    cfg.NonIdempotentAddrBase = 64'h0200_0000;
    cfg.NonIdempotentLength = 64'h1_0000;
`elsif CVA6_IO
    cfg.NrNonIdempotentRules = 2;
    cfg.NonIdempotentAddrBase = {64'h1000_0000, 64'h0c00_0000};
    cfg.NonIdempotentLength = {64'h1000, 64'h0400_0000};
`endif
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

  localparam logic [63:0] MtimeAddr = 64'h0200_bff8;
  localparam logic [63:0] MtimecmpAddr = 64'h0200_4000;
  logic [63:0] mtime, mtimecmp;
`ifdef CVA6_TIMER
  localparam bit HasTimer = 1;
  // Start above 32 bits so a truncated time read cannot pass.
`ifdef CVA6_TIMER_DIV10
  // Linux only. The 100 MHz clock drives the 10 MHz timebase in the DTB.
  logic [3:0] divider;
  always @(posedge clk) begin
    if (!rst_n) begin
      mtime <= 64'h1_0000_0000;
      divider <= 0;
    end else if (divider == 9) begin
      mtime <= mtime + 1;
      divider <= 0;
    end else divider <= divider + 1;
  end
`else
  always @(posedge clk) begin
    if (!rst_n) mtime <= 64'h1_0000_0000;
    else mtime <= mtime + 1;
  end
`endif
`else
  localparam bit HasTimer = 0;
  assign mtime = '0;
`endif
  wire timer_irq = HasTimer && (mtime >= mtimecmp);
  wire supervisor_irq;
`ifndef CVA6_IO
  assign supervisor_irq = 0;
`endif
