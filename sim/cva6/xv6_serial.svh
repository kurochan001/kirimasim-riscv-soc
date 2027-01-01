// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// A one-source level-sensitive gateway and a byte-wide UART for the shell run.
localparam logic [63:0] PriorityReg = 64'h0c00_0028, EnableReg = 64'h0c00_2080;
localparam logic [63:0] Threshold = 64'h0c20_1000, Claim = Threshold + 4;
localparam logic [63:0] Uart = 64'h1000_0000;
localparam logic [95:0] Command = {"echo XV6_OK", 8'h0a};
logic [7:0] ier, lcr, dll, dlm, fcr, previous_tx;
logic [2:0] source_priority, threshold_value;
logic enabled, pending, in_service, tx_empty_irq, prompted, finished;
integer received;
wire rx_ready = prompted && received < 12;
wire [7:0] input_byte = rx_ready ? Command[95-8*received -: 8] : 8'd0;
wire rx_irq = rx_ready && ier[0];
wire tx_irq = tx_empty_irq && ier[1];
wire [7:0] iir = rx_irq ? 8'hc4 : tx_irq ? 8'hc2 : 8'hc1;
wire [63:0] io_addr = req.ar.addr;
wire io_read = io_addr == Claim || io_addr == Uart || io_addr == Uart+2 || io_addr == Uart+5;
wire plic_aw = req.aw.addr == Claim || req.aw.addr == PriorityReg ||
               req.aw.addr == Threshold || req.aw.addr == EnableReg;
wire io_aw = plic_aw || (req.aw.addr >= Uart && req.aw.addr <= Uart+3);
wire io_write = aw.addr >= PriorityReg && aw.addr < Exit;
wire [2:0] io_ar_size = io_addr == Claim ? 3'd2 : 3'd0;
wire [2:0] io_aw_size = plic_aw ? 3'd2 : 3'd0;
wire [7:0] io_be = (wr_addr < Uart ? 8'h0f : 8'h01) << wr_addr[2:0];
wire [31:0] io_payload = w.data >> (8*wr_addr[2:0]);
wire [63:0] io_value = io_addr == Claim ? {32'd10, 32'd0} :
    io_addr == Uart+5 ? ((64'h60 | rx_ready) << 40) :
    io_addr == Uart+2 ? {40'd0, iir, 16'd0} : {56'd0, input_byte};
assign supervisor_irq = pending && enabled && source_priority > threshold_value;

always @(posedge clk) begin
    if (!rst_n) begin
        enabled <= 0;
        pending <= 0;
        in_service <= 0;
        source_priority <= 0;
        threshold_value <= 0;
        tx_empty_irq <= 0;
        ier <= 0;
        lcr <= 0;
        fcr <= 0;
        dll <= 0;
        dlm <= 0;
        prompted <= 0;
        received <= 0;
        previous_tx <= 0;
        finished <= 0;
    end else begin
        // A request present during service is sampled again after completion.
        if (!in_service && (rx_irq || tx_irq)) pending <= 1;
        if (req.ar_valid && rsp.ar_ready && io_read) begin
            case (io_addr)
                Claim: begin
                    if (!supervisor_irq || in_service) $fatal(1, "unexpected UART claim");
                    pending <= 0;
                    in_service <= 1;
                    $display("IO claim %0d 10", cycle);
                end
                Uart+2: if (!rx_irq && tx_irq) tx_empty_irq <= 0;
                Uart: begin
                    if (!rx_ready || lcr != 3) $fatal(1, "unexpected UART receive");
                    $display("IO rx %0d %h", cycle, input_byte);
                    received <= received + 1;
                end
                default: ;
            endcase
        end
        if (writing && buffered && io_write) begin
            if (w.strb !== io_be) $fatal(1, "wrong device strobe");
            case (wr_addr)
                PriorityReg: source_priority <= io_payload[2:0];
                EnableReg: enabled <= io_payload[10];
                Threshold: threshold_value <= io_payload[2:0];
                Claim: begin
                    if (!in_service || io_payload != 10) $fatal(1, "unexpected completion");
                    in_service <= 0;
                    $display("IO complete %0d 10", cycle);
                end
                Uart+3: lcr <= io_payload[7:0];
                Uart+2: fcr <= io_payload[7:0];
                Uart+1: begin
                    if (lcr[7]) dlm <= io_payload[7:0];
                    else begin
                        ier <= io_payload[7:0];
                        if (!ier[1] && io_payload[1]) tx_empty_irq <= 1;
                    end
                end
                Uart: begin
                    if (lcr[7]) dll <= io_payload[7:0];
                    else begin
                        if (lcr != 3 || {dlm, dll} != 3 || ier != 3 || fcr != 7)
                            $fatal(1, "wrong UART configuration");
                        $display("IO tx %0d %h", cycle, io_payload[7:0]);
                        $fflush();
                        tx_empty_irq <= 1;
                        previous_tx <= io_payload[7:0];
                        if ({previous_tx, io_payload[7:0]} == 16'h2420) begin
                            if (!prompted) prompted <= 1;
                            else if (received == 12) finished <= 1;
                        end
                    end
                end
                default: $fatal(1, "unexpected MMIO write");
            endcase
        end
        if (finished && rsp.b_valid && req.b_ready && aw.addr == Uart) begin
            $display("XV6 prompt %0d", cycle);
            #1;
            $finish;
        end
    end
end
