// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// Serial input and output are observed on the pins, independently of MMIO.
task automatic inject_byte(input reg [7:0] value);
    begin
        @(negedge clk);
        $display("SOC rx %0d %h", cycles, value);
        uart_rx = 0;
        repeat (8) @(negedge clk);
        for (integer bit_no = 0; bit_no < 8; bit_no++) begin
            uart_rx = value[bit_no];
            repeat (8) @(negedge clk);
        end
        uart_rx = 1;
        repeat (8) @(negedge clk);
    end
endtask

initial if ($test$plusargs("uart_test")) begin
    // The worker writes '.' only after the receiver has blocked.
    wait (putchar && d_wdata == 32'h2e);
    inject_byte("P");
    wait (d_req && d_gnt && d_we && d_addr == 32'h20028 && d_wdata == 0);
    inject_byte("!");
    inject_byte("#");
    wait (d_req && d_gnt && d_we && d_addr == 32'h20028 && d_wdata == 1);
    repeat (1600) @(negedge clk);
    inject_byte("?");
end

reg [7:0] decoded;
initial if ($test$plusargs("uart_test")) forever begin
    @(negedge uart_tx);
    repeat (4) @(negedge clk);
    if (uart_tx !== 0) $fatal(1, "TX start bit");
    for (integer bit_no = 0; bit_no < 8; bit_no++) begin
        repeat (8) @(negedge clk);
        decoded[bit_no] = uart_tx;
    end
    repeat (8) @(negedge clk);
    if (uart_tx !== 1) $fatal(1, "TX stop bit");
`ifdef SOC_VERIFY
    serial_mon.sample_pin(1, decoded);
`endif
    $display("SOC tx %0d %h", cycles, decoded);
end

reg prev_external = 0, prev_overrun = 0;
always @(posedge clk) if (rst_n) begin
    if (uart_irq !== prev_external) $display("SOC external %0d %b", cycles, uart_irq);
    if (bus.uart_status[2] !== prev_overrun) $display("SOC overrun %0d %b", cycles, bus.uart_status[2]);
    prev_external <= uart_irq;
    prev_overrun <= bus.uart_status[2];
end
