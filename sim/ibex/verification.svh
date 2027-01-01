// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// Construct passive UVM components directly. soc_tb owns reset and test duration.
import uvm_pkg::*;

class uart_scoreboard extends uvm_scoreboard;
    int sent, received, lost, failures;
    bit tx_pending, rx_pending;
    logic [7:0] expected_tx, expected_rx;

    function new(string name, uvm_component parent);
        super.new(name, parent);
    endfunction

    function void observe_rx(logic [7:0] value);
        if (rx_pending) lost++;
        else begin
            rx_pending = 1;
            expected_rx = value;
        end
    endfunction

    function void observe_tx(logic [7:0] value);
        if (!tx_pending || expected_tx !== value) failures++;
        tx_pending = 0;
        sent++;
    endfunction

    function void write_byte(logic [7:0] value);
        if (tx_pending) failures++;
        expected_tx = value;
        tx_pending = 1;
    endfunction

    function void read_byte(logic [7:0] value);
        if (!rx_pending || expected_rx !== value) failures++;
        rx_pending = 0;
        received++;
    endfunction
endclass

class uart_monitor extends uvm_monitor;
    uart_scoreboard sb;
    function new(string name, uvm_component parent, uart_scoreboard target);
        super.new(name, parent);
        sb = target;
    endfunction
    function void sample_pin(bit tx, logic [7:0] value);
        if (tx) sb.observe_tx(value);
        else sb.observe_rx(value);
    endfunction
endclass

class bus_monitor extends uvm_monitor;
    uart_scoreboard sb;
    bit pending_read;
    int responses;
    function new(string name, uvm_component parent, uart_scoreboard target);
        super.new(name, parent);
        sb = target;
    endfunction
    function void sample_bus(bit request, bit wr, logic [31:0] addr, wdata,
                             bit valid, logic [31:0] rdata);
        if (valid) responses++;
        if (pending_read && valid) sb.read_byte(rdata[7:0]);
        if (request && wr && addr == 'h20020) sb.write_byte(wdata[7:0]);
        pending_read = request && !wr && addr == 'h20020;
    endfunction
endclass

uart_scoreboard sb;
uart_monitor serial_mon;
bus_monitor data_mon;

reg drop, duplicate, injected = 0, last_valid = 0;
wire bus_d_valid;
wire suppress = drop && !injected && bus_d_valid;
wire replay = duplicate && !injected && last_valid && !bus_d_valid;
assign d_valid = (bus_d_valid && !suppress) || replay;

reg [31:0] pc_high, pc_low, pc_recovered;
int task_priority;
bit receiver_waiting, rx_enabled;
covergroup task_coverage;
    mask_cp: coverpoint rx_enabled { bins masked = {0}; bins enabled = {1}; }
    priority_cp: coverpoint task_priority { bins low = {1}; bins high = {2}; }
    waiting_cp: coverpoint receiver_waiting { bins awake = {0}; bins waiting = {1}; }
endgroup
task_coverage observations;

initial begin
    sb = new("scoreboard", null);
    serial_mon = new("serial_monitor", null, sb);
    data_mon = new("data_monitor", null, sb);
    observations = new;
    drop = $test$plusargs("drop_once");
    duplicate = $test$plusargs("duplicate_once");
    if (!$value$plusargs("high=%h", pc_high) || !$value$plusargs("low=%h", pc_low) ||
        !$value$plusargs("recovered=%h", pc_recovered)) $fatal(1, "missing task PCs");
end

// Decode RX separately from the driver, at the centers of the data bits.
reg [7:0] observed_rx;
initial forever begin
    @(negedge uart_rx);
    repeat (4) @(negedge clk);
    for (integer i = 0; i < 8; i++) begin
        repeat (8) @(negedge clk);
        observed_rx[i] = uart_rx;
    end
    repeat (8) @(negedge clk);
    if (uart_rx !== 1) $fatal(1, "RX stop bit");
    serial_mon.sample_pin(0, observed_rx);
end

always @(posedge clk) if (rst_n) begin
    last_valid <= bus_d_valid;
    if (suppress || replay) begin
        injected <= 1;
        $display("VERIFY inject %0d %b %b", cycles, suppress, replay);
    end
    data_mon.sample_bus(d_req && d_gnt, d_we, d_addr, d_wdata, d_valid, d_rdata);
    if (core.perf_instr_ret_wb &&
        (core.pc_id == pc_high || core.pc_id == pc_low || core.pc_id == pc_recovered)) begin
        receiver_waiting = core.pc_id == pc_low;
        task_priority = receiver_waiting ? 1 : 2;
        rx_enabled = bus.uart_enabled;
        observations.sample();
        $display("VERIFY sample %0d %b %0d %b", cycles, rx_enabled, task_priority, receiver_waiting);
    end
end

task automatic report_verification;
    begin
        $display("VERIFY score %0d %0d %0d %0d %0d %b %b", data_mon.responses,
                 sb.sent, sb.received, sb.lost, sb.failures, sb.tx_pending, sb.rx_pending);
    end
endtask

// IEEE 1800-2023 §16.12. Each antecedent fixes the following clock's response.
i_response: assert property (@(posedge clk) disable iff (!rst_n) i_req && i_gnt |=> i_valid)
    else $display("VERIFY missing_i %0d", $sampled(cycles));
i_idle: assert property (@(posedge clk) disable iff (!rst_n) !(i_req && i_gnt) |=> !i_valid)
    else $display("VERIFY extra_i %0d", $sampled(cycles));
d_response: assert property (@(posedge clk) disable iff (!rst_n) d_req && d_gnt |=> d_valid)
    else $display("VERIFY missing_d %0d", $sampled(cycles));
d_idle: assert property (@(posedge clk) disable iff (!rst_n) !(d_req && d_gnt) |=> !d_valid)
    else $display("VERIFY extra_d %0d", $sampled(cycles));
