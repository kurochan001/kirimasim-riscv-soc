# CVA6 run guide and results

[日本語](CVA6.ja.md) · [Plan](PLAN.md#cva6) · [Architecture](ARCHITECTURE.md#cva6)

## M7a-1 first fetch

Use Git, Python 3.12 and [kirimasim](https://github.com/kurochan001/kirimasim#building) on macOS or Linux. Set `KIRIMASIM` to the executable path if needed. Run `make m7a-1` or `python3 tools/cva6.py all`. The first fetch needs no firmware or cross compiler.

| Python action | Work under `build/cva6/` |
| --- | --- |
| `fetch` | Download the [pinned files](../rtl/cva6/sources.toml) to `source/` and verify SHA-256. |
| `build` | Copy the inputs into `design/`, apply the changes below and write `rtl.f` and `build.json`. |
| `run` | Check the prepared files, run kirimasim, and save `fetch/events.log`, `stderr.log` and `run.json`. The default host time limit is 180 seconds. |
| `check` | Verify hashes and the AXI read, then write `fetch/result.json`. |

The [testbench](../sim/cva6/fetch_tb.sv) starts hart 0 in the upstream [RV64 Linux configuration](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv). It sets `FpgaEn=0` for simulation. The configuration includes M/S/U, Sv39, eight PMP entries, a 16 KiB I-cache and a 32 KiB D-cache. The harness uses behavioral SRAM and holds reset for eight clocks. It accepts the first read on the AXI address channel and stops before sending any data. The test requires a two-beat request with eight bytes per beat at `0x80000000` within 4,096 clocks. An initial write fails.

[Observed on 2027-01-01](results/cva6-m7a-1.json) with kirimasim 0.7.5, VM, four states, seed 0. The address handshake occurred at cycle 260 after reset release, with `ARLEN=1` and `ARSIZE=3`. This checks RTL elaboration and the initial request. Instruction retirement, RAM accesses and OS boots require separate tests. Warnings about constant comparisons, unreachable sequences and display formats remain in the simulator diagnostics.

## Source selection and changes

- The [CVA6 list](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/Flist.cva6) and [HPDcache list](https://github.com/openhwgroup/cv-hpdcache/blob/84793b6b6729e889f042b9f96d8a3df907843029/rtl/hpdcache.Flist) give 241 RTL files. The lock also covers 13 headers, [CVFPU](https://github.com/openhwgroup/cvfpu/tree/355c388ed0899643d41194aed22d3bd2c09e84b3), its [division unit](https://github.com/pulp-platform/fpu_div_sqrt_mvp/tree/86e1f558b3c95e91577c41b2fc452c86b04e85ac) and the patch below. The upstream files retain their Solderpad and Apache notices and are downloaded separately.
- Apply the RTL portions of [CVA6’s HPDcache patch](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/verif/patches/hpdcache-bufferable-attribute.patch) to provide the bufferable attribute. Exclude its standalone testbench.
- Add the numeric finish argument 1 to `$fatal` in `utils_macros.svh` before its diagnostic string (IEEE 1800-2023 §20.10). The assertion still terminates the run.
