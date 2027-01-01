// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// One S context, one pending source and a polled byte-wide UART.
localparam logic [63:0] PriorityReg = 64'h0c00_0028, EnableReg = 64'h0c00_2080;
localparam logic [63:0] Threshold = 64'h0c20_1000, Claim = Threshold + 4;
localparam logic [63:0] Uart = 64'h1000_0000;
`ifdef CVA6_PLIC
localparam bit PlicTest = 1;
`else
localparam bit PlicTest = 0;
`endif
localparam logic [63:0] SideEffect = PlicTest ? Claim : Uart;
localparam bit Uncached = !config_pkg::is_inside_cacheable_regions(Cfg, SideEffect);
localparam bit NonIdempotent = config_pkg::is_inside_nonidempotent_regions(Cfg, SideEffect);
logic pending, enabled, in_service;
logic [2:0] source_priority, threshold_value;
logic [7:0] lcr, dll, dlm;
logic rx_full;
`ifdef CVA6_XV6
localparam bit Xv6 = 1;
`else
localparam bit Xv6 = 0;
`endif
logic [7:0] ier, fcr;
wire [63:0] io_addr = req.ar.addr;
wire io_read = io_addr == Claim || io_addr == Uart || io_addr == Uart+5;
wire plic_aw = req.aw.addr == Claim || req.aw.addr == PriorityReg ||
               req.aw.addr == Threshold || req.aw.addr == EnableReg;
`ifdef CVA6_XV6_DISK
localparam logic [63:0] Snapshot = 64'h1000_0010;
wire snapshot_aw = req.aw.addr == Snapshot;
wire snapshot_write = aw.addr == Snapshot;
`else
wire snapshot_aw = 0, snapshot_write = 0;
`endif
wire io_aw = snapshot_aw || plic_aw || req.aw.addr == Uart || req.aw.addr == Uart+1 || req.aw.addr == Uart+3 ||
             (Xv6 && req.aw.addr == Uart+2);
wire io_write = snapshot_write || (aw.addr >= PriorityReg && aw.addr < Exit);
wire [2:0] io_ar_size = io_addr == Claim ? 3'd2 : 3'd0;
`ifdef CVA6_PLATFORM
// The original HELLO64 image writes a full XLEN diagnostic character.
// Byte writes at this address still access the UART.
wire console_aw = !Xv6 && req.aw.addr == Uart && req.aw.size == 3;
wire console_write = !Xv6 && wr_addr == Uart && aw.size == 3;
`else
wire console_aw = 0, console_write = 0;
`endif
wire [2:0] io_aw_size = (console_aw || snapshot_aw) ? 3'd3 : plic_aw ? 3'd2 : 3'd0;
wire [7:0] io_be = (console_write || snapshot_write) ? 8'hff : (wr_addr < Uart ? 8'h0f : 8'h01) << wr_addr[2:0];
wire [31:0] io_payload = w.data >> (8*wr_addr[2:0]);
wire [63:0] io_value = io_addr == Claim ? {32'd10, 32'd0} :
    io_addr == Uart+5 ? ((64'h60 | rx_full) << 40) : 64'ha5;
assign supervisor_irq = pending && enabled && source_priority > threshold_value;

initial begin
    $display("IO attrs %h %b %b", SideEffect, Uncached, NonIdempotent);
    if (!Uncached || !NonIdempotent) $fatal(1, "unsafe read attributes");
end

always @(posedge clk) begin
    if (!rst_n) begin
        pending <= !Xv6;
        in_service <= 0;
        enabled <= 0;
        source_priority <= 0;
        threshold_value <= 0;
        rx_full <= !Xv6;
        ier <= 0;
        fcr <= 0;
        lcr <= 0;
        dll <= 0;
        dlm <= 0;
    end else begin
        if (req.ar_valid && rsp.ar_ready && io_read) begin
            if (io_addr == Claim) begin
                if (!pending || !enabled || in_service) $fatal(1, "invalid claim");
                pending <= 0;
                in_service <= 1;
                $display("IO claim %0d 10", cycle);
            end else if (io_addr == Uart) begin
                if (lcr != 3 || !rx_full) $fatal(1, "invalid receive");
                rx_full <= 0;
                $display("IO rx %0d a5", cycle);
            end
        end
        if (writing && buffered && io_write) begin
            if (w.strb !== io_be) $fatal(1, "device strobe");
            case (wr_addr)
`ifdef CVA6_XV6_DISK
                Snapshot: begin
                    case (w.data)
                        1: $writememh("before.hex", ram, Words/2, Words-1);
                        2: $writememh("after.hex", ram, Words/2, Words-1);
                        default: $fatal(1, "invalid checkpoint");
                    endcase
                    $display("XV6 snapshot %0d %0d", cycle, w.data);
                    $fflush();
                end
`endif
                PriorityReg: source_priority <= io_payload[2:0];
                EnableReg: enabled <= io_payload[10];
                Threshold: threshold_value <= io_payload[2:0];
                Claim: begin
                    if (!in_service || io_payload != 10) $fatal(1, "invalid completion");
                    in_service <= 0;
                    $display("IO complete %0d %0d", cycle, io_payload);
                end
                Uart+3: lcr <= io_payload[7:0];
                Uart+2: fcr <= io_payload[7:0];
                Uart+1: begin
                    if (lcr[7]) dlm <= io_payload[7:0];
                    else if (Xv6) ier <= io_payload[7:0];
                    else $fatal(1, "unexpected IER access");
                end
                Uart: begin
                    if (console_write) $display("CVA6 char %0d %h", cycle + 1, w.data);
                    else if (lcr[7]) dll <= io_payload[7:0];
                    else begin
                        if (lcr != 3 || {dlm, dll} != (Xv6 ? 3 : 1) ||
                            (Xv6 && (ier != 3 || fcr != 7))) $fatal(1, "UART configuration");
                        $display("IO tx %0d %h", cycle, io_payload[7:0]);
                    end
                end
                default: $fatal(1, "unhandled MMIO write");
            endcase
        end
    end
end

`ifndef CVA6_XV6
// PC 0x80000204 is the unused fall-through load. It must reach decode
// before the forward branch redirects the frontend to 0x8000020c.
`define CVA6_PIPE dut.i_cva6_top.gen_cva6.i_cva6.i_cva6_pipeline
always @(posedge clk) if (rst_n) begin
    if (`CVA6_PIPE.fetch_valid_if_id[0] && `CVA6_PIPE.fetch_ready_id_if[0] &&
        `CVA6_PIPE.fetch_entry_if_id[0].address == Boot + 'h204)
        $display("IO decode %0d %h", cycle, `CVA6_PIPE.fetch_entry_if_id[0].instruction[31:0]);
    if (`CVA6_PIPE.resolved_branch.valid && `CVA6_PIPE.resolved_branch.pc == Boot + 'h200)
        $display("IO branch %0d %h %b %b", cycle, `CVA6_PIPE.resolved_branch.target_address,
                 `CVA6_PIPE.resolved_branch.is_taken, `CVA6_PIPE.resolved_branch.is_mispredict);
end
`undef CVA6_PIPE
`endif
