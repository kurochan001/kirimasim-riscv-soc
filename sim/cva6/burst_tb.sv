// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
`include "axi_types.svh"

module burst_tb;
  `include "config.svh"
  `include "axi_ram.svh"

  localparam logic [63:0] Start = Boot + 'hffe0;
  initial begin
    clk = 0;
    forever #5 clk = ~clk;
  end

  task automatic address(input logic [4:0] id);
    req.aw.id = id;
    req.aw.addr = Start;
    req.aw.size = 3;
    req.aw.len = 3;
    req.aw.burst = 1;
    req.aw_valid = 1;
    do @(posedge clk); while (!rsp.aw_ready);
    @(negedge clk);
    req.aw_valid = 0;
  endtask

  task automatic beat(input logic [63:0] value, input logic [7:0] strobe, input bit last);
    req.w.data = value;
    req.w.strb = strobe;
    req.w.last = last;
    req.w_valid = 1;
    do @(posedge clk); while (!rsp.w_ready);
    @(negedge clk);
    req.w_valid = 0;
  endtask

  task automatic response;
    axi_b_chan_t held;
    while (!rsp.b_valid) @(negedge clk);
    held = rsp.b;
    repeat (3) begin
      @(negedge clk);
      if (rsp.b_valid !== 1 || rsp.b !== held) $fatal(1, "unstable B response");
    end
    req.b_ready = 1;
    @(negedge clk);
    req.b_ready = 0;
  endtask

  task automatic read_back;
    axi_r_chan_t held;
    req.ar.id = 5'h13;
    req.ar.addr = Start;
    req.ar.burst = 1;
    req.ar.len = 3;
    req.ar.size = 3;
    req.ar_valid = 1;
    do @(posedge clk); while (!rsp.ar_ready);
    @(negedge clk);
    req.ar_valid = 0;
    for (integer n = 0; n < 4; n++) begin
      while (!rsp.r_valid) @(negedge clk);
      held = rsp.r;
      repeat (n + 1) begin
        @(negedge clk);
        if (rsp.r_valid !== 1 || rsp.r !== held) $fatal(1, "unstable R response");
      end
      req.r_ready = 1;
      @(negedge clk);
      req.r_ready = 0;
    end
  endtask

  initial begin
    rst_n = 0;
    req = '0;
    kill_reservation = 0;
    repeat (4) @(negedge clk);
    rst_n = 1;
    // Full-width transfer with the first data beat ahead of the address.
    beat(64'h1020304050607080, 'hff, 0);
    repeat (2) @(negedge clk);
    address(3);
    beat(64'h1122334455667788, 'hff, 0);
    beat(64'hffeeddccbbaa9988, 'hff, 0);
    repeat (3) @(negedge clk);
    beat(64'h0123456789abcdef, 'hff, 1);
    response();
    read_back();

    // Address first, then sparse strobes, including a beat with no active lanes.
    address(7);
    repeat (2) @(negedge clk);
    beat(64'hff00ff00ff00ff00, 'haa, 0);
    beat(64'hdeadbeef12345678, 'h81, 0);
    beat(64'hdeadbeefcafebabe, 'h00, 0);
    beat(64'h8899aabbccddeeff, 'h3c, 1);
    response();
    read_back();
    repeat (3) @(negedge clk);
    if (rsp.r_valid || rsp.b_valid || writing || buffered) $fatal(1, "undrained bus");
    $display("CVA6 burst %0d", cycle);
    $finish;
  end

  always @(posedge clk) if (rst_n) begin
    if (rsp.b_valid && !req.b_ready) $display("AXI stall_b %0d", cycle);
    if (rsp.r_valid && !req.r_ready) $display("AXI stall_r %0d", cycle);
  end
endmodule
