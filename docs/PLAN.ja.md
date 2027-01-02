# 開発計画

[概要](../README.ja.md) · [English](PLAN.md) · [Ibex](#ibex) · [FreeRTOS](#freertos) · [CVA6 と xv6](#cva6) · [Linux](#linux) · [検証](#検証) · [性能](#性能)

**目標は、kirimasim 上の CVA6（RV64）がリセットから Linux ユーザー空間まで命令を実行し、UART 越しにシェルを操作できることです。** 最初の実用例は Ibex（RV32）上の FreeRTOS とします。[M0～M6 の実行記録](IBEX.ja.md)と [M7a-1～M7a-7 の実測](CVA6.ja.md)を収録しています。各工程の記述は合格条件です。リンク先の既存実績と本プロジェクトの結果は区別して記録します。

## Ibex

### M0　リセットから最初の文字出力まで

最初の成果物は、クリーンな作業環境で再実行できる小さな SoC と、成功も失敗も検出するテストです。[kirimasim-bench の W2](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/README.md) を出発点にします。

1. [W2 の RTL 一覧](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2-coremark.toml)から Ibex の出典、コミット、チェックサムを固定します。ライセンスと帰属を記録し、[テストベンチ](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/tb.sv)の RAM と MMIO を参考に専用トップを作ります。元のベンチマークは変更しません。
2. [ビルド処理](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/tools/build_w2.py)を参考に、RV32I・ILP32 でスタック設定、`.bss` 初期化、`main` 呼び出し、終了処理を組み込みます。ELF の配置を検査し、32bit リトルエンディアンのワード列を `$readmemh` で読みます。乗除算拡張は初期設定で無効です。
3. リセット解除はサンプリングエッジから離し、命令・データ両ポートで受理した要求ごとに次クロックで応答を 1 回返します。連続要求とバイト書き込みを単独で試験します。
4. [W2 の終了処理](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/tb.sv#L123-L134)は書き込みを受理した時点で `$finish` を呼びます。専用トップでは終了コードを保存し、次のクロックから両ポートの新規要求の受理を止めます。終了書き込みと同時に受理した命令フェッチも含め、全応答を次のクロックで確認します。未応答・重複・バスエラーを検査してから判定し、シミュレーションを終了します。
5. **合格条件**は、最初のフェッチが `0x00100080`、RAM の自己検査が成功、`HELLO` を単独の行に出力、終了レジスタへの 0 の書き込みと両ポートの応答検査が完了することです。非ゼロ終了と無限ループは別のイメージで実行し、[負例の判定](#負例の判定)を確認します。

| RV32 のアドレス | 用途 |
| --- | --- |
| `0x00100000–0x0013ffff` | 256 KiB RAM。先頭 128 バイトをベクタ用に確保し、`_start` は `0x00100080` に置きます。 |
| `0x00020000` / `0x00020004` | 文字出力 / 終了コード |
| `0x00020008` / `0x0002000c` | W2 のサイクル数 / 実行回数 |
| `0x00020010` / `0x00020018` | M1 の `mtime` / `mtimecmp` のベース。各 64bit を上下 32bit でアクセスします。 |

M5 の UART レジスタ `0x00020020`、`0x00020024`、`0x00020028` の動作は [Ibex の実行手順](IBEX.ja.md)に記載しています。

### M1　割り込みと例外復帰

W2 では `irq_timer_i` が 0 に固定されています。比較器で `mtime >= mtimecmp` の間だけ割り込みを要求し、リセット時は比較値を最大にします。RV32 では時刻を上位・下位・上位の順に読み、上位が変わったら読み直します。比較値の更新では、下位を全ビット 1 にしてから上位、下位の順に書きます。桁上がり試験ではテストベンチから下位を桁上がり直前に設定し、初期値を記録します。読み出し途中の桁上がりで再試行し、比較値の更新途中に誤割り込みが生じないことを確認します。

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

M3 の[負例](#負例の判定)ではタイマ割り込み線を遮断します。A の待機開始後にタイマが比較値に達し、B のカウンタが制限サイクル直前まで増え続け、A が再開しないことを確認します。通常のプリエンプション試験では、A が再開して保存値と B の進捗を確認した場合にだけ合格とします。

## CVA6

### M7a　RV64 共通基盤

[上流の RV64 Linux 用構成](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv)を候補に、単一 hart、RV64GC、M/S/U、PMP、Sv39、キャッシュを備えた構成を固定します。FPGA 用のクロックやメモリに依存する箇所はシミュレーション用に分離し、変更点と使用するファイル一覧を残します。

**M1 完了後、FreeRTOS の開発と並行して M7a-1 と M7a-2 に着手します。** 最小構成で RTL の展開可否と実効速度を早めに確認します。以下は M7a の内部工程です。

| 工程 | OS を載せる前の合格条件 |
| --- | --- |
| M7a-1　RTL 展開 | kirimasim でコンパイルと展開に成功し、リセット解除後に所定のアドレスへの最初の命令フェッチを確認します。 |
| M7a-2　RV64 最小構成 | `0x80000000` を RAM の先頭候補とします。64bit 演算と上位 32bit を含むロード・ストアを検査し、診断用 MMIO に `HELLO64` を出力します。短い固定試験で初回の[性能測定](#性能)を行います。 |
| M7a-3　メモリと AXI | RAM 容量、イメージの重なり、実行・キャッシュ属性を検査します。バースト、書き込みストローブ、LR/SC の成功・失敗、AMO の戻り値と更新後のメモリを照合します。 |
| M7a-4　特権モード | M→S→U の移行、例外の委譲、CSR のアクセス権、PMP による拒否を確認します。 |
| M7a-5　MMU | Sv39 の変換、命令・データのページフォルト、ページテーブル更新と `sfence.vma` 後の再アクセスを確認します。 |
| M7a-6　タイマと周辺回路 | CLINT 相当のタイマ、`rdtime`、S モードでの PLIC の割り込み取得・完了、16550 互換 UART の送受信を個別に試験します。下記の MMIO と時刻取得の検査も行います。 |
| M7a-7　性能測定 | 共通基盤で M7a-2 の固定試験を再実行し、実効速度、RAM 初期化時間、最大 RSS と構成差を記録します。 |

M7a が通れば **M7b と M8 を並行して進められます**。xv6 固有のディスク移植は Linux 起動の前提から外します。

#### 副作用のある MMIO

候補の [NonIdempotentLength](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv#L101-L109) は全要素が 0 で、[構成生成時](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/include/build_config_pkg.sv#L183)に `NonIdemPotenceEn` が無効になります。[特権仕様 20240411 §2.6.7](https://docs.riscv.org/reference/isa/v20240411/priv/machine.html) に従い、UART 受信レジスタと [PLIC の Claim レジスタ（§7.1）](https://docs.riscv.org/reference/plic/v1.0.0/plic-claims.html)を含む領域を非冪等に設定します。キャッシュの対象外であることと、[投機的な読み出しの抑止](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/load_unit.sv#L314-L341)を別々に検査します。

UART に 1 バイト、PLIC に割り込み 1 件を用意し、それぞれ分岐予測ミスで破棄される経路に読み出し命令を置きます。実際にその経路が破棄されたこと、デバイスへの読み出しが 0 件であることを確認します。続く正しい経路で元のバイトと割り込み ID をそれぞれ 1 回だけ取得し、同じ ID で完了を通知します。

#### 時刻の読み出しと割り込み

候補 RTL の [CSR 読み出し処理](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/csr_regfile.sv#L894-L910)には `CSR_TIME` の専用分岐がなく、[未対応の読み出し](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/csr_regfile.sv#L1186)は[不正命令例外](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/csr_regfile.sv#L3124-L3131)になります。M7a-6 では S モードで `rdtime` を実行し、例外の有無を記録し、例外発生時は原因と処理先を確認します。例外を使う構成では、M モードで MMIO の `mtime` を読んで結果を返し、次の命令に復帰するところまで試します。複数回の読み値を前後の `mtime` と照合し、時間の進みを確認します。タイマ割り込みの中継は別に試験します。

### M7b　xv6 のシェルまで

- [xv6 の起動処理](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/start.c)は M モードから直接実行し、[固定メモリマップ](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/memlayout.h)の UART、PLIC、割り込み番号、`PHYSTOP` を SoC モデルに合わせます。
- 確認した CVA6 構成は `SstcEn=0` です。xv6 の起動時と[割り込み再設定時](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/trap.c)の `stimecmp` 操作を M モードのタイマ中継に移植します。M7a-6 の時刻取得経路を使います。M モードで `rdtime` をエミュレートする場合は、[xv6 の例外委譲設定](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/start.c#L30-L33)を調整し、この例外が M モードに届くことを確認します。OpenSBI を介さずに期限を再設定し、繰り返し割り込みを受けられることを確認します。
- [ページテーブルウォーカー](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/cva6_mmu/cva6_ptw.sv#L559-L598)が A/D ビット未設定で例外を出すため、移植版で葉 PTE の A と書き込み可能ページの D を事前設定し、権限違反の例外も検査します。
- 初期案では `fs.img` 用の RAM ディスクを使います。[ページアロケータ](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/kalloc.c#L27-L55)が初期化時に空きページを書き換えるため、物理 RAM の上限（範囲外の先頭アドレス）を `RAM_END` とし、ページ境界に揃えた `[PHYSTOP, RAM_END)` をディスク専用に予約します。ビルド時にイメージが予約範囲に収まり、他の領域と重ならないことを検査し、[カーネルページテーブル](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/vm.c#L39-L44)に予約範囲を読み書き可能でマッピングします。`kinit()` の前後で `fs.img` のハッシュが元のイメージと一致し、ページング有効化後も最初の書き込み前に同じ内容を読めることを合格条件にします。
- 上流の [virtio-mmio block v2](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/virtio_disk.c) を使う場合は、DMA とキャッシュの整合性、完了割り込みも確認します。どの移植差分を適用したかを結果に残します。

**合格条件**は、`init` が `sh` を起動し、UART から送った `echo XV6_OK` に対して独立した出力行 `XV6_OK` と次のプロンプトを確認することです。

## Linux

[2027年1月1日の実行記録](LINUX.ja.md#kirimasim-でのカーネル実行開始)では、kirimasim で OpenSBI から Linux の先頭命令まで確認しました。翌日には Linux 用のタイマー設定でも[同じ命令に到達](LINUX.ja.md#実行時間の目安)しました。[M8 のタイマー試験](LINUX.ja.md#kirimasim-での-sbi-タイマー試験)も kirimasim で `SBI_TIMER_OK` まで進み、下記の M8 の条件を確認しました。M9 の PID 1 と M10 のシェルは引き続き kirimasim での検証が必要です。

[上流 CVA6 の Linux 手順](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/tutorials/software/linux.md)は FPGA 向けです。本プロジェクトでは、シミュレーション開始前に RAM にイメージを配置し、リセット解除から CPU の RTL でブート処理を実行します。初回は SD カードや U-Boot を使わず、単一 hart で動く最小構成にします。

### M8　OpenSBI から S モードへ

1. RTL と同じアドレス・割り込み定義からデバイスツリーを作成します。CPU の ISA、MMU、RAM、`timebase-frequency`、タイマ、PLIC、UART、`/chosen/stdout-path` をドライバの要件と照合します。無効な拡張は宣言しません。
2. [OpenSBI Generic](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/docs/platform/generic.md) の [FW_PAYLOAD](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/docs/firmware/fw_payload.md) に小さな S モードのテストを組み込みます。リセット直後のコードが hart ID と DTB の物理アドレスを設定し、M モードで OpenSBI に入ります。
3. **合格条件**として、S モードで DTB を読み、SBI のバージョンを取得します。OpenSBI が MMIO タイマから時刻を取得できることと、必要に応じて [TIME CSR のエミュレーション](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/lib/sbi/sbi_emulate_csr.c#L64-L73)を経て S モードの `rdtime` が進むことを確認します。
4. SBI TIME で最初の割り込みを受け、将来の絶対時刻を次の期限に設定します。[SBI v3.0 §6.1](https://docs.riscv.org/reference/sbi/_attachments/riscv-sbi.pdf#page=24) に従い、マスクの有無にかかわらず保留ビットが解除されることを検査します。通常処理が進み、期限前の再突入がなく、次の期限でもう一度割り込みを受け、解除後に通常処理へ戻れば合格です。OpenSBI の表示後に停止した場合は、最後の PC と特権モードを残します。

### M9　Linux カーネルと最初のユーザープロセス

- ペイロードを RV64 Linux の `Image` に切り替えます。[Linux 起動仕様](https://docs.kernel.org/arch/riscv/boot.html)に従い、カーネル入口で S モード、`a0=hart ID`、`a1=DTB の物理アドレス`、`satp=0`、`Image` の 2 MiB 境界配置を確認します。常駐ファームウェアと PMP 保護領域は予約し、DTB とカーネルの重なりをビルド時に拒否します。
- シリアルコンソール、タイマ、割り込みコントローラをカーネルに組み込みます。早期コンソール、Sv39 有効化、通常の UART への移行、タイマ動作を区切って観測します。S モードでの時刻取得と、U モードの `/init` から読み取る単調時刻がともに進むことを検査します。初期 RAM 容量は各イメージの占有範囲と展開後の空き容量から決めます。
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
- 初期の自動回帰には M0～M3 の短い試験を入れます。RV64 の単体試験と M8 は所要時間を測って追加します。xv6 と Linux の全起動は長時間枠で明示的に実行します。
- 実行ごとに結果 JSON とコンソールログを残します。期待する実行結果を `expected`、観測した実行結果を `observed`、試験の合否を `verdict` に記録します。最終到達点、サイクル数、実時間、最大 RSS も保存します。
- 通常は全波形の出力を止め、直近の命令確定時の PC、特権モード、例外原因、割り込み、MMIO を保持します。異常時は同じ入力で該当区間の波形を取得し、最後に進んだ処理と最初の不一致を特定します。

### 負例の判定

実行結果は `PASS`、`FAIL`、`TIMEOUT` に分けます。`TIMEOUT` を期待する負例では、指定したサイクル上限に達したことを必ず確認します。回帰試験では、実行結果が期待どおりで、指定した事象をすべて確認でき、予期しないエラーがない場合にだけ `verdict` を `PASS` にします。未実行の試験は `NOT_RUN` として合格数から除外します。

| 試験 | `expected` | 合格に必要な観測 |
| --- | --- | --- |
| [M0](#ibex) 正常終了 | `PASS` | 初回フェッチ、RAM 自己検査、`HELLO`、終了コード 0、両ポートの応答検査完了 |
| [M0](#ibex) 非ゼロ終了 | `FAIL` | 予定した非ゼロの終了コードと終了書き込みへの応答を確認し、両ポートの検査に合格 |
| [M0](#ibex) 無限ループ | `TIMEOUT` | 指定したループに到達し、制限サイクル直前にもその範囲で命令の実行が確定 |
| [M3](#freertos) 割り込み遮断 | `TIMEOUT` | A が待機に入り、タイマ期限を過ぎても A は再開せず、試験終盤の複数回の観測で B のカウンタが増加 |

例えば M3 の遮断試験では、起動直後の停止やホスト側の時間切れも `observed` が `TIMEOUT` になり得ます。所定のサイクル数に達しなかった場合や、B の進捗を確認できなかった場合は `verdict` を `FAIL` にします。以下は想定どおりに進んだ場合の JSON 抜粋例です。

```json
{
  "test": "m3_timer_masked",
  "expected": "TIMEOUT",
  "observed": "TIMEOUT",
  "verdict": "PASS",
  "last_event": "task_b_running",
  "task_a_blocked": true,
  "timer_due": true,
  "cycle_limit_reached": true,
  "task_b_progress": true,
  "task_a_resumed": false
}
```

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

**CVA6 の測定対象は 32bit の `cv32a65x` です。** [0.7.5 の入力](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-12-29/cva6-coremark-0.7.5.json#L53-L59)と[以前の測定記録](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-11-27/p4-coremark-profile.json#L3053-L3066)の SIR と RAM のハッシュが一致し、[構成ファイルの記録](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-11-27/p4-coremark-profile.json#L327-L368)から [XLEN=32 の RTL](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/a9adcf481395d3b1355afda40df1c8bde10a0e40/flow/designs/src/cva6/core/include/cv32a65x_config_pkg.sv#L12-L59) を辿れます。この値から RV64 Linux の起動時間は見積もれません。RV64 で測った速度と日数は [Linux の実行時間の目安](LINUX.ja.md#実行時間の目安)にあります。

M7a-2 と M7a-7 では同じ RV64 イメージと測定区間を使います。ホスト条件、状態数、波形設定を揃え、ビルド、RAM 初期化、リセット解除後の実行にかかった時間を分けます。実効速度は測定区間のサイクル数をその区間の実時間で割ります。M8 以降はリセット解除から OpenSBI、カーネル入口、PID 1、シェル応答までの累積サイクル数と実時間を記録します。

kirimasim 0.7.6 には、長時間試験を途中から再開する機能がありません。チェックポイントは kirimasim の計画で提案されている段階です。長時間試験に必要な定期保存と終了時の保存は [kirimasim#489](https://github.com/kurochan001/kirimasim/issues/489) で要望しています。利用できるようになったら、短い試験で連続実行と再開後の命令確定履歴、UART 出力、判定の一致を確認してから失敗解析に使います。M10 の最終合格には引き続きリセットからの連続実行を求めます。
