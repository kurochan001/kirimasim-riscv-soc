# 開発計画

[概要](../README.ja.md) · [English](PLAN.md) · [Ibex](#ibex) · [FreeRTOS](#freertos) · [CVA6 と xv6](#cva6) · [Linux](#linux) · [検証](#検証) · [性能](#性能)

**目標は、kirimasim 上の CVA6（RV64）がリセットから Linux ユーザー空間まで命令を実行し、UART 越しにシェルを操作できることです。** 最初の実用例は Ibex（RV32）上の FreeRTOS とします。全工程は計画段階です。リンク先の既存実績と本プロジェクトの結果は区別して記録します。

## Ibex

### M0　リセットから最初の文字出力まで

最初の成果物は、クリーンな作業環境で再実行できる小さな SoC と、成功も失敗も検出するテストです。[kirimasim-bench の W2](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/README.md) を出発点にします。

1. [W2 の RTL 一覧](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2-coremark.toml)から Ibex の出典、コミット、チェックサムを固定します。ライセンスと帰属を記録し、[テストベンチ](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/tb.sv)の RAM と MMIO を参考に専用トップを作ります。元のベンチマークは変更しません。
2. [ビルド処理](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/tools/build_w2.py)を参考に、RV32I・ILP32 でスタック設定、`.bss` 初期化、`main` 呼び出し、終了処理を組み込みます。ELF の配置を検査し、32bit リトルエンディアンのワード列を `$readmemh` で読みます。乗除算拡張は初期設定で無効です。
3. リセット解除はサンプリングエッジから離し、命令・データ両ポートで受理した要求ごとに次クロックで応答を 1 回返します。連続要求とバイト書き込みを単独で試験します。
4. **合格条件**は、最初のフェッチが `0x00100080`、RAM の自己検査が成功、`HELLO` を 1 行出力、終了レジスタに 0 を書き込むことです。別のイメージで非ゼロ終了と無限ループを起こし、失敗とタイムアウトを区別します。

| RV32 のアドレス | 用途 |
| --- | --- |
| `0x00100000–0x0013ffff` | 256 KiB RAM。先頭 128 バイトをベクタ用に確保し、`_start` は `0x00100080` に置きます。 |
| `0x00020000` / `0x00020004` | 文字出力 / 終了コード |
| `0x00020008` / `0x0002000c` | W2 のサイクル数 / 実行回数 |
| `0x00020010` / `0x00020018` | M1 で追加する `mtime` / `mtimecmp` のベース案。各 64bit を上下 32bit でアクセスします。 |

### M1　割り込みと例外復帰

W2 では `irq_timer_i` が 0 に固定されています。比較器で `mtime >= mtimecmp` の間だけ割り込みを要求し、リセット時は比較値を最大にします。RV32 では時刻を上位・下位・上位の順に読み、上位が変わったら読み直します。比較値の更新では、下位を全ビット 1 にしてから上位、下位の順に書きます。桁上がりと更新途中の誤割り込みも試験します。

[Ibex のベクタ動作](https://ibex-core.readthedocs.io/en/latest/03_reference/exception_interrupts.html)に合わせ、256 バイト境界の `mtvec` 基底に同期例外、基底＋`0x1c` にタイマ割り込みの分岐を置きます。W2 がゼロで埋める先頭 128 バイトにベクタを格納できるよう、リンカとイメージ生成を一緒に変更します。CSR 命令を使うビルドでは `Zicsr` を指定します。

**合格条件**は、`ecall` の復帰先、マスク中の割り込み抑止、解除後の受理、比較値更新による解除を確認し、複数回のタイマ割り込みから `mret` で復帰して元の計算結果が一致することです。

## FreeRTOS

[公式の RISC-V 移植手順](https://www.freertos.org/Using-FreeRTOS-on-RISC-V)と[トラップ処理](https://github.com/FreeRTOS/FreeRTOS-Kernel/blob/0218bddf1ed7eee464ebfa432f73781d2030312d/portable/GCC/RISC-V/portASM.S)を基に、M モード、単一 hart で始めます。`configMTIME_BASE_ADDRESS` と `configMTIMECMP_BASE_ADDRESS`、タイマ周波数、tick 周期、ISR スタックを実装と合わせます。

| 工程 | 実装と合格条件 |
| --- | --- |
| M2　起動 | アプリケーションタスクを 1 つ作成し、スケジューラを開始します。最初のタスクが動作し、`vTaskDelay` の後に tick が進んだことを確認して終了します。 |
| M3　プリエンプション | 高優先度 A が 2 tick 待機し、低優先度 B が `yield` せずカウンタを更新します。タイマ割り込みで A が再開し、B の進捗と A の保存値を複数回検査します。 |
| M4　タスク間通信 | Queue の順序と件数、Semaphore による起床、Mutex での相互排他と優先度継承を別々に検査します。待ち時間切れの経路も通します。 |
| M5　UART | MMIO 文字出力を診断用に残し、UART の送受信と外部割り込みを追加します。テストベンチからコマンドを送り、受信割り込みで起床したタスクの応答とオーバーラン後の復帰を検査します。 |
| M6　検証環境 | UVM モニタとスコアボードでバスと UART を照合し、SVA で応答の欠落・重複を検出します。故意に応答を 1 回落とす試験で検出器を確認し、割り込みマスク・優先度・待機状態のカバレッジを保存します。 |

M3 の回帰試験では、割り込み線を遮断した負例も実行します。A の復帰が観測されない場合は制限サイクルで打ち切ります。起動メッセージだけでは成功にしません。

## CVA6

### M7a　RV64 共通基盤

[上流の RV64 Linux 用構成](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv)を候補に、単一 hart、RV64GC、M/S/U、PMP、Sv39、キャッシュを備えた構成を固定します。FPGA 用のクロックやメモリに依存する箇所はシミュレーション用に分離し、変更点と使用するファイル一覧を残します。

| 確認対象 | OS を載せる前の合格条件 |
| --- | --- |
| コアとバス | RTL の展開とリセット解除に成功し、64bit 演算、上位 32bit を含むロード・ストア、LR/SC、AMO、バースト、書き込みストローブが期待値と一致します。 |
| 特権と MMU | M→S→U の移行と例外の委譲、PMP 拒否、Sv39 の変換、命令・データのページフォルト、`sfence.vma` 後の再アクセスを確認します。 |
| 時刻と割り込み | CLINT 相当のタイマ、`rdtime` の読み出し経路、PLIC の S モードでの割り込み受理・完了、16550 互換 UART の送受信を個別に試験します。 |
| メモリ | RAM を `0x80000000` から配置する案を試します。実装容量、実行・キャッシュ属性、イメージの重なりを検査し、初期化時間とホストのメモリ消費を測ります。 |

M7a が通れば **M7b と M8 を並行して進められます**。xv6 固有のディスク移植は Linux 起動の前提から外します。

### M7b　xv6 のシェルまで

- [xv6 の起動処理](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/start.c)は M モードから直接実行し、[固定メモリマップ](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/memlayout.h)の UART、PLIC、割り込み番号、`PHYSTOP` を SoC モデルに合わせます。
- 確認した CVA6 構成は `SstcEn=0` です。xv6 の起動時と[割り込み再設定時](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/trap.c)の `stimecmp` 操作を M モードのタイマ中継に移植します。[ページテーブルウォーカー](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/cva6_mmu/cva6_ptw.sv#L559-L598)が A/D ビット未設定で例外を出すため、移植版で葉 PTE の A と書き込み可能ページの D を事前設定し、権限違反の例外も検査します。
- 初期案は `fs.img` を載せた RAM ディスク用ドライバです。上流の [virtio-mmio block v2](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/virtio_disk.c) を使う場合は、DMA とキャッシュの整合性、完了割り込みも確認します。どの移植差分を適用したかを結果に残します。

**合格条件**は、`init` が `sh` を起動し、UART から送った `echo XV6_OK` に対して独立した出力行 `XV6_OK` と次のプロンプトを確認することです。

## Linux

[上流 CVA6 の Linux 手順](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/tutorials/software/linux.md)は FPGA 向けです。本プロジェクトでは、シミュレーション開始前に RAM にイメージを配置し、リセット解除から CPU の RTL でブート処理を実行します。初回は SD カードや U-Boot を使わず、単一 hart で動く最小構成にします。

### M8　OpenSBI から S モードへ

1. RTL と同じアドレス・割り込み定義からデバイスツリーを作成します。CPU の ISA、MMU、RAM、`timebase-frequency`、タイマ、PLIC、UART、`/chosen/stdout-path` をドライバの要件と照合します。無効な拡張は宣言しません。
2. [OpenSBI Generic](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/docs/platform/generic.md) の [FW_PAYLOAD](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/docs/firmware/fw_payload.md) に小さな S モードのテストを組み込みます。リセット直後のコードが hart ID と DTB の物理アドレスを設定し、M モードで OpenSBI に入ります。
3. **合格条件**は、S モード側で DTB を読めること、SBI のバージョンを取得できること、SBI TIME で予約した割り込みを受け、再設定して通常処理に戻れることです。OpenSBI の表示後に停止した場合は、最後の PC と特権モードを残します。

### M9　Linux カーネルと最初のユーザープロセス

- ペイロードを RV64 Linux の `Image` に切り替えます。[Linux 起動仕様](https://docs.kernel.org/arch/riscv/boot.html)に従い、カーネル入口で S モード、`a0=hart ID`、`a1=DTB の物理アドレス`、`satp=0`、`Image` の 2 MiB 境界配置を確認します。常駐ファームウェアと PMP 保護領域は予約し、DTB とカーネルの重なりをビルド時に拒否します。
- シリアルコンソール、タイマ、割り込みコントローラをカーネルに組み込みます。早期コンソール、Sv39 有効化、通常の UART への移行、タイマ動作を区切って観測します。初期 RAM 容量は各イメージの占有範囲と展開後の空き容量から決めます。
- [組み込み initramfs](https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html) に静的リンクした `/init` と `/dev/console` を用意します。**合格条件**は、`/init` が `getpid() == 1` を確認し、`uname` の OS 名が `Linux`、マシン名が `riscv64` と一致した場合にだけ `LINUX_PID1_OK` を 1 行出力して待機することです。カーネルのバナーは途中経過として扱います。

### M10　最終目標の 64bit Linux シェル

initramfs に RV64 向けの静的リンク版 BusyBox を追加します。`/init` は M9 と同じ自己検査後、コンソールで `/bin/sh` を起動します。テストベンチで次の順序を確認します。

| 操作 | UART 出力の合格条件 |
| --- | --- |
| リセットから連続実行 | `LINUX_PID1_OK` の後にシェルのプロンプトが現れます。 |
| `uname -m` を送信 | `riscv64` が独立した行に現れ、プロンプトに戻ります。 |
| 実行ごとに変える番号で `printf 'SOC_OK_%s\n' 4711` を送信 | 例では `SOC_OK_4711` の完全一致行と次のプロンプトを確認します。入力のエコーでは成立しません。 |

**最終合格**には、同じ手順で再ビルドし、kirimasim 上でリセットから再現できることが必要です。途中に panic、予期しないトラップ、タイムアウトがあれば失敗とし、合格時はテストベンチがシミュレーションを終了します。QEMU はソフトウェアの事前確認、Verilator は同じ RTL とイメージでの切り分けに使います。

## 検証

### 再現と失敗解析

- M0 から、取得、ビルド、実行、判定を分け、Make と Python から同じ試験を呼び出せる構成にします。RTL、OS、ツールチェーン、kirimasim の版、適用パッチ、ビルド設定、イメージのハッシュ、実行コマンド、seed を記録します。
- 初期の自動回帰には M0～M3 の短い試験を入れます。RV64 の単体試験と M8 は所要時間を測って追加します。xv6 と Linux の全起動は長時間枠で明示的に実行し、未実行の試験は `NOT_RUN` と表示します。
- 実行ごとに結果 JSON とコンソールログを残します。判定は `PASS`、`FAIL`、`TIMEOUT` に分け、最終到達点、サイクル数、実時間、最大 RSS を記録します。正常終了コードだけで合格にはしません。
- 通常は全波形の出力を止め、直近の命令確定時の PC、特権モード、例外原因、割り込み、MMIO を保持します。異常時は同じ入力で該当区間の波形を取得し、最後に進んだ処理と最初の不一致を特定します。

### kirimasim シリーズとの連携案

| ツール | このプロジェクトで確認すること |
| --- | --- |
| `kirima-lint`・`kirima-uvm` | RTL とテストベンチの静的検査、バス・割り込み・UART の照合 |
| `kirimasim-formal`・`kirimasim-unr` | 応答や割り込みの性質の検証、未到達候補と刺激不足の区別。証明条件と未確定の結果を保存します。 |
| `kirimasim-regress` | SoC 設定、イメージ、実行条件を固定した前回結果との差分 |
| `kirima-db`・`kirimasim-vscode` | ELF の行情報と PC を対応付け、C ソース、命令、RTL 波形、OS のタスク切り替えを同じ時間軸で追跡します。 |

## 性能

参考値は Apple M5 Max、kirimasim 0.7.5、`--tier=native`、4 値、コンパイルを除く CoreMark 1 反復の中央値です。

| 既存の測定対象 | サイクル数 | 実時間 | 実効速度 |
| --- | ---: | ---: | ---: |
| [Ibex](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/BENCHMARKS.md#ibex-0-7-5) | 433,198 | 1.5546 秒 | 約 27.9 万サイクル/秒 |
| [CVA6 の合成用構成](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/BENCHMARKS.md#cva6-0-7-5) | 1,051,805 | 44.793 秒 | 約 2.35 万サイクル/秒 |

**CVA6 の測定対象は 32bit の `cv32a65x` です。** [0.7.5 の入力](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-12-29/cva6-coremark-0.7.5.json#L53-L59)と[以前の測定記録](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-11-27/p4-coremark-profile.json#L3053-L3066)の SIR と RAM のハッシュが一致し、[構成ファイルの記録](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-11-27/p4-coremark-profile.json#L327-L368)から [XLEN=32 の RTL](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/a9adcf481395d3b1355afda40df1c8bde10a0e40/flow/designs/src/cva6/core/include/cv32a65x_config_pkg.sv#L12-L59) を辿れます。この値から RV64 Linux の起動時間は見積もれません。

M7a で RV64 の短い固定試験を測り直します。M8 以降は OpenSBI、カーネル入口、PID 1、シェル応答までの累積サイクル数と実時間を記録し、ビルド時間、波形の有無、状態数、ホスト条件を揃えて比較します。
