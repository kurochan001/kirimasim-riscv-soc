// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// Standalone reproducer. No CVA6 sources or firmware required.
module vector_repro;
  logic active, save, use_second;
  logic [7:0] first, second, selected, saved;

  always_comb begin
    use_second = 0;
    if (active) use_second = 1;
    saved = 0;
    if (save) saved = selected;
  end

  always_comb begin
`ifdef VECTOR_MUX
    if (use_second) selected = second;
    else selected = first;
`else
    selected = first;
    if (use_second) selected = second;
`endif
  end

  initial begin
    first = 8'h12;
    second = 8'h12;
    active = 0;
    save = 0;
    #1;
    active = 1;
    #1;
    if (selected !== 8'h12 || saved !== 0) $fatal(1, "equal inputs");
    $display("equal %h %h", selected, saved);
    second = 8'h34;
    #1;
    if (selected !== 8'h34 || saved !== 0) $fatal(1, "distinct inputs");
    $display("distinct %h %h", selected, saved);
    save = 1;
    #1;
    if (selected !== 8'h34 || saved !== 8'h34) $fatal(1, "save");
    $display("save %h %h", selected, saved);
    $finish;
  end
endmodule
