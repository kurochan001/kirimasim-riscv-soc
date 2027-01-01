// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// Single UART source, M and S PLIC contexts. All side effects occur once
// per accepted AR or committed buffered W, independent of response stalls.
localparam logic [63:0] Serial = 64'h1000_0000;
localparam logic [63:0] Plic = 64'h0c00_0000;
localparam logic [63:0] Msip = 64'h0200_0000;
function automatic bit word_device(input logic [63:0] addr);
    return (addr == Msip || (addr >= Plic && addr < Serial)) && addr[1:0] == 0;
endfunction

wire uart_ar = req.ar.addr >= Serial && req.ar.addr < Serial+8;
wire uart_aw = req.aw.addr >= Serial && req.aw.addr < Serial+8;
wire io_read = uart_ar || word_device(req.ar.addr);
wire io_aw = uart_aw || word_device(req.aw.addr);
wire io_write = (wr_addr >= Serial && wr_addr < Serial+8) || word_device(wr_addr);
wire [2:0] io_ar_size = uart_ar ? 0 : 2;
wire [2:0] io_aw_size = uart_aw ? 0 : 2;

logic [7:0] lcr, ier, mcr, scr, dll, dlm;
logic fifo, tx_pending, claimed;
logic [2:0] uart_priority, m_threshold, s_threshold;
logic [31:0] m_enable, s_enable;
logic [7:0] input_bytes [0:63];
logic [5:0] consumed;
logic [1:0] prompts;
logic [119:0] recent;
logic pid1, done;
initial $readmemh("commands.hex", input_bytes);

wire rx = ((prompts == 1 && consumed < 9) || prompts == 2) && input_bytes[consumed] != 0;
wire rx_irq = ier[0] && rx;
wire tx_irq = ier[1] && tx_pending;
wire [7:0] iir = {fifo, fifo, 2'b00, rx_irq ? 4'h4 : tx_irq ? 4'h2 : 4'h1};
wire pending = !claimed && (rx_irq || tx_irq);
assign machine_irq = pending && m_enable[10] && uart_priority > m_threshold;
assign supervisor_irq = pending && s_enable[10] && uart_priority > s_threshold;

logic [31:0] reg_data;
always_comb begin
    reg_data = 0;
    case (req.ar.addr)
        Serial: reg_data = lcr[7] ? dll : rx ? input_bytes[consumed] : 0;
        Serial+1: reg_data = lcr[7] ? dlm : ier;
        Serial+2: reg_data = iir;
        Serial+3: reg_data = lcr;
        Serial+4: reg_data = mcr;
        Serial+5: reg_data = 32'h60 | rx;
        Serial+6: reg_data = mcr[4] ? {mcr[3],mcr[2],mcr[0],mcr[1],4'b0} : 8'hb0;
        Serial+7: reg_data = scr;
        Msip: reg_data = msip;
        Plic+'h28: reg_data = uart_priority;
        Plic+'h1000: reg_data = pending ? 1024 : 0;
        Plic+'h2000: reg_data = m_enable;
        Plic+'h2080: reg_data = s_enable;
        Plic+'h200000: reg_data = m_threshold;
        Plic+'h201000: reg_data = s_threshold;
        Plic+'h200004: reg_data = machine_irq ? 10 : 0;
        Plic+'h201004: reg_data = supervisor_irq ? 10 : 0;
        default: reg_data = 0;
    endcase
end
wire [63:0] io_value = {32'b0,reg_data} << (req.ar.addr[2:0]*8);
wire [31:0] value = w.data >> (wr_addr[2:0]*8);
wire [7:0] tx = value[7:0];
wire [127:0] history = {recent, tx};

always @(posedge clk) begin
    if (!rst_n) begin
        msip <= 0;
        lcr <= 0;
        ier <= 0;
        mcr <= 0;
        scr <= 0;
        fifo <= 0;
        dll <= 1;
        dlm <= 0;
        tx_pending <= 0;
        claimed <= 0;
        m_enable <= 0;
        s_enable <= 0;
        uart_priority <= 0;
        m_threshold <= 0;
        s_threshold <= 0;
        consumed <= 0;
        prompts <= 0;
        recent <= 0;
        pid1 <= 0;
        done <= 0;
    end else begin
        if (req.ar_valid && rsp.ar_ready && io_read) begin
            case (req.ar.addr)
                Serial: if (!lcr[7] && rx) begin
                    $display("UART rx %0d %h", cycle, input_bytes[consumed]);
                    consumed <= consumed + 1;
                end
                Serial+2: if (iir[3:0] == 2) tx_pending <= 0;
                Plic+'h200004, Plic+'h201004: if (reg_data == 10) claimed <= 1;
                default: ;
            endcase
        end
        if (writing && buffered && io_write) begin
            case (wr_addr)
                Serial: if (lcr[7]) dll <= tx;
                else if (!mcr[4]) begin
                    $display("UART tx %0d %h", cycle, tx);
                    $fflush();
                    tx_pending <= 1;
                    recent <= history[119:0];
                    if (history[103:0] == "SBI_TIMER_OK\n" ||
                        history[119:0] == "SBI_TIMER_FAIL\n" ||
                        history[95:0] == "Kernel panic") done <= 1;
                    if (history[103:0] == "LINUX_PID1_OK") pid1 <= 1;
                    if (pid1 && history[15:0] == "# ") begin
                        prompts <= prompts + 1;
                        if (prompts == 2) done <= 1;
                    end
                end
                Serial+1: if (lcr[7]) dlm <= tx;
                else begin
                    ier <= tx & 15;
                    if (!ier[1] && tx[1]) tx_pending <= 1;
                end
                Serial+2: fifo <= tx[0];
                Serial+3: lcr <= tx;
                Serial+4: mcr <= tx & 31;
                Serial+7: scr <= tx;
                Msip: msip <= value[0];
                Plic+'h28: uart_priority <= value[2:0];
                Plic+'h2000: m_enable <= value & 1024;
                Plic+'h2080: s_enable <= value & 1024;
                Plic+'h200000: m_threshold <= value[2:0];
                Plic+'h201000: s_threshold <= value[2:0];
                Plic+'h200004, Plic+'h201004: if (value == 10) claimed <= 0;
                default: ;
            endcase
        end
    end
end
