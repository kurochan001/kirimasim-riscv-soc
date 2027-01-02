# RV64 Linux の起動とシェル

[English](LINUX.md) · [合格条件](PLAN.ja.md#linux) · [QEMU の記録](results/linux-qemu.json)

## kirimasim でのカーネル実行開始

**2027年1月1日、CVA6 が Linux 6.18.71 の先頭命令を S モードで実行しました。** OpenSBI v1.10 が表示した移行先と、CVA6 の命令ログおよび命令確定ログを照合しました。[実行条件、ログ抜粋、SHA-256](results/linux-kernel-entry.json) を保存しています。

[UART 出力の全文](results/linux-kirimasim-uart.txt)は、記録した `events.log` の `UART tx` バイトを送信順に並べ、改行を LF に統一したものです。[README の図](images/kirimasim-rv64-opensbi.svg)はこのログの 2～10 行目、12 行目、46～48 行目を抜粋して表示しています。

| 観測点 | サイクル | 確認した内容 |
| --- | ---: | --- |
| UART の最初の送信 | 1,751,665 | 続いて `OpenSBI v1.10` を出力 |
| OpenSBI からの復帰 | 4,405,852 | M モードの `0x8000644a` で `mret` を実行 |
| Linux の先頭命令 | 4,405,866 | S モードの `0x80200000` で `0x5a4d` が確定。読み込んだ `Image` の先頭 2 バイトと一致 |
| 命令ログの最後の完全な行 | 4,405,998 | カーネル実行開始から 132 サイクル後 |

引き渡し直前に OpenSBI は `satp` に 0、`a0` に hart ID の 0、`a1` に DTB の物理アドレス `0x82200000` を設定しました。カーネルの開始アドレスは 2 MiB 境界にあります。

**カーネルへの移行を確認して、意図的に停止しました。** 監視処理は16時00分36秒（日本時間）に先頭命令をログから検出し、`SIGTERM` を送りました。ログの書き出しと検出には時間差があります。シェル試験の `result.json` には `simulation error or timeout` と記録されていますが、終了コードは `-15`、`host_timeout` は `false` です。停止までに致命的なエラーを示すログはありませんでした。

カーネルの初期化完了、PID 1 による `LINUX_PID1_OK` の出力、シェル応答は未確認です。S モードのタイマーは[専用の試験](#kirimasim-での-sbi-タイマー試験)で確認しました。[M8～M10](PLAN.ja.md#linux) の合格には追加の検証が必要です。

### 実行条件と警告

- Apple M5 Max 上の macOS で kirimasim 0.7.5（`6a1240968549`）を使用しました。ネイティブ実行、4 状態、シード 0 で、コンパイルと終了処理を含む実時間は 8,781.4 秒（約 2 時間 26 分）でした。
- CVA6 は `fpga_linux_cv64a6`（RV64、`FpgaEn=0`、単一 hart、RAM 128 MiB）で、[例外入口選択の回避策](CVA6.ja.md#例外入口の選択)を適用しました。タイマーは 1 クロックごとに 1 進めました。
- ストアのアドレスキューが空という命令トレーサーの警告が 1 件ありました。引き渡しの確認には命令確定ログも使いました。ほかに成立しないアサーションのシーケンス 5 件、常に偽となる比較 1 件、表示書式 42 件の警告が残っています。

通常の `make rtl-linux-native` はシェル応答まで進む設定です。保存済みのログでは、次のコマンドで先頭命令と直前の 4 命令を再確認できます。

```sh
grep -B 4 -m 1 '^1 0x0000000080200000 ' build/cva6/linux-native/trace_hart_0_commit.log
```

## kirimasim での SBI タイマー試験

**2027年1月2日、kirimasim 0.7.6 で `make rtl-sbi` が正常に終了しました。** OpenSBI から S モードの[当時の試験プログラム](https://github.com/kurochan001/kirimasim-riscv-soc/blob/16c9ad06ec54c4bb19190c06b71c3af47c4e3ee0/firmware/linux/sbi.S)に移り、タイマー割り込みを 2 回処理して `SBI_TIMER_OK` を出力しました。この試験では Linux を読み込みません。[実行記録](results/linux-sbi-kirimasim.json) · [UART 出力の全文](results/linux-sbi-kirimasim-uart.txt)

| M8 の条件 | 命令ログで確認した内容 |
| --- | --- |
| S モードへの移行 | 4,327,880 サイクルで `0x80200000` を実行。`a0=0`、`a1=0x82200000`、`satp=0` |
| DTB の読み出し | 先頭 4 バイトが DTB の識別値と一致 |
| SBI の版 | `0x03000000`（3.0） |
| 時刻の進行 | 続けて読んだ `rdtime` が `0x10042105c` から `0x100421396` に増加。OpenSBI が代わりに読み出した値 |
| 1 回目の割り込み | 期限 `0x10042d9fe` に対し、処理中の時刻は `0x10042dfda` |
| 2 回目の割り込み | 期限 `0x10043a620` に対し、処理中の時刻は `0x10043ab62` |
| 再設定後の保留解除 | 3 回の設定とも、直後に読んだ `sip` のタイマービットは 0 |
| 通常処理への復帰 | 割り込みの前に通常のループを 16,178 回と 16,235 回、最後の復帰後に 1 回実行 |

**M8 には未確認の条件が 1 つ残っています。** 計画では、割り込みのマスクの有無にかかわらず保留ビットが解除されることを求めています。この実行での再設定は、3 回とも S モードの割り込み全体を止め（`sstatus.SIE=0`）、タイマー割り込みは許可した（`sie.STIE=1`）状態でした。タイマー割り込みを個別にマスクした `sie.STIE=0` の場合は試していません。

この確認は、[現在の試験プログラム](../firmware/linux/sbi.S)に[追加しました](https://github.com/kurochan001/kirimasim-riscv-soc/commit/c8c38ca17fc449adbb6720c3a3ba47dfebbecb7c)。2 回の割り込みのあとにタイマー割り込みだけをマスクし、割り込みが入らずに保留ビットが立つことと、次の期限を設定すると消えることを検査します。QEMU と [Verilator](results/linux-sbi-verilator-masked.json) では `SBI_TIMER_OK` まで進みました。kirimasim では未確認です。

合否は、試験プログラムの判定と上の表の命令ログで決めています。Verilator との比較は参考で、合否には使っていません。[Verilator の記録](results/linux-sbi-verilator.json)とは、確定した 3,770,629 命令の特権モード、アドレス、命令コードがすべて一致しました。UART の 2,866 バイト、タイマー割り込み線の変化 4 回、終了した 4,436,455 サイクルも一致しています。OpenSBI の起動中に出た例外 9 件は、CSR と semihosting の有無を調べる処理によるものです。

Apple M5 Max で 4 状態の VM、シード 0 を使い、コンパイルを含む実時間は 9,803.4 秒（約 2 時間 43 分）でした。命令トレーサーの警告 1 件、成立しないアサーションのシーケンス 5 件、常に偽となる比較 1 件、表示書式 42 件の警告が出ています。

## QEMU でのソフトウェア試験

QEMU の `virt` で Linux 6.18.71 が起動し、静的リンクした BusyBox 1.37 のシェルでコマンドを実行できました。2 回のビルドで読み込む 4 領域のハッシュが一致し、異なる番号で応答を確認しました。M8～M10 の合格には別途 kirimasim での確認が必要です。

Python 3.12 以降、GNU Make、RISC-V 用のベアメタル GCC と objcopy、LLVM、LLD、dtc、`qemu-system-riscv64` を使います。Apple Silicon では Homebrew の `llvm` と `lld` も検索します。必要に応じて `PYTHON` と `RISCV_CC` を指定してください。

```sh
make qemu-sbi
make qemu-linux
make linux-console
```

1 行目で S モードのタイマー試験を行います。2 行目でカーネルの起動表示、PID 1 の確認、2 つのコマンド、各結果行と次のプロンプトを検査します。3 行目は対話用です。`#` が表示されたら `uname -m` を試せます。終了は Ctrl-A に続けて X です。ネットワークもホストのディスクも接続しません。ビルド済みなら `python3 tools/linux_qemu.py --interactive --reuse` で起動できます。

## メモリ配置

| 物理アドレス | 内容 |
| --- | --- |
| `0x80000000` | RAM 128 MiB の先頭に OpenSBI v1.10 Generic FW_PAYLOAD |
| `0x80200000` | S モードの試験プログラムまたは 2 MiB 境界の Linux Image |
| `0x82100000` | a0 に hart ID、a1 に DTB の物理アドレスを入れるリセットコード |
| `0x82200000` | RV64 単一 hart、Sv39、10 MHz、CLINT、PLIC、UART の DTB |
| `0x84000000` | Linux 起動時のみ外部 newc initramfs |

起動レジスタと配置は [RISC-V の起動規約](https://docs.kernel.org/arch/riscv/boot.html)に従います。公開カーネルのバイナリをそのまま使えるよう、[initramfs](https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html) はデバイスツリー経由で渡します。計画にあるカーネル組み込み方式は未検証です。自作の `/init` が PID 1、Linux、riscv64、単調時計の進行を確認してから `LINUX_PID1_OK` を出力し、`/bin/sh -i` を実行します。

初回は版を固定した OpenSBI と Alpine v3.23 riscv64 の linux-lts、busybox-static のバイナリパッケージを取得し、使用時に毎回ハッシュを検査します。取得物や生成バイナリは Git 管理外の `build/linux/` に置きます。取得元、ビルド指定、ツールの版とハッシュは `build.json`、`boot.json`、`qemu.json` に、端末の出力は `qemu.log` に残ります。タイマー試験は `sbi-test/` に分けています。配布元の更新で旧版が消えた場合は、保存しておいた同じパッケージを使います。

## 回路の長時間試験

**Linux の試験では `mtime` を 10 クロックに 1 進めます。** 1 クロックに 1 進む以前の設定では、[Verilator の診断で起動が進まなくなった](#タイマー割り込みで-linux-の診断が停止)ためです。シミュレーションのクロックは 100 MHz なので、DTB に書いた 10 MHz と一致します。`make rtl-sbi` は 1 クロックに 1 のままです。

以前の設定で作った `build/cva6/linux/` の入力は、native の起動時に拒否されます。別名で退避してから `make rtl-linux` で作り直してください。

[CVA6 の手順](CVA6.ja.md)に従って `KIRIMASIM` を設定し、リポジトリ直下で実行します。

| コマンド | 内容 | ホスト時間の初期上限 |
| --- | --- | --- |
| `make rtl-sbi` | OpenSBI と S モードのタイマー試験 | 24 時間 |
| `make rtl-linux` | OpenSBI、Linux、PID 1、シェルのコマンド実行 | 72 時間 |
| `make linux-status` | 両試験の実行位置と直近の端末出力を表示 | 読み取りのみ |

開始時に `SBI_RTL_SECONDS` または `LINUX_RTL_SECONDS` を指定できます。例えば `make rtl-linux LINUX_RTL_SECONDS=604800` で 1 週間に延長できます。別に 10 億サイクルの上限があります。命令ログの保存領域を確保してください。出力先は `build/cva6/sbi` と `build/cva6/linux` です。実行中に同じ試験を重ねて起動するとファイルが上書きされます。`python3 tools/linux_status.py --follow` で監視し、Ctrl-C で監視だけを終了できます。表示する時刻はログの更新時刻と上限の目安です。リセットから最初の端末出力まで時間がかかります。

M7a のトラップベクタ選択の修正、4 状態 VM、シード 0 を使います。専用の AXI モデルは整列したバーストと 32/64bit のアトミック操作に対応します。単一 hart の CLINT は、Linux では 10 クロックに 1、SBI の試験では 1 クロックに 1 進みます。16550 互換のレジスタと、UART を割り込み源 10 とする PLIC は起動試験用の最小構成です。テストベンチはプロンプトを待って 2 行を別々に送ります。最終書き込みの応答、UART が受信したバイト列、端末の応答、特権モードの遷移を照合します。入力記録は `inputs.json`、終了結果は `result.json` です。[各工程の合格判定](PLAN.ja.md#linux)には、端末の応答に加えて引き渡し時のレジスタ、タイマー動作、予期しないトラップの有無などの確認が必要です。

## Verilator での診断

kirimasim 用の入力ができたら `python3 tools/linux_diagnostic.py sbi` または `python3 tools/linux_diagnostic.py linux` で、同じ RAM と端末入力を別の作業場所にコピーしてハッシュを照合します。診断用の実行ファイルは共通なので 1 件ずつ実行します。`python3 tools/linux_status.py --verilator` で出力を確認できます。

[Verilator 5.054 の記録](results/linux-sbi-verilator.json)では 4,327,879 サイクルで S モードの試験プログラムに入り、MTIP が 2 回立ち上がって解除されました。`SBI_TIMER_OK` を出力し、4,436,455 サイクルで最後の書き込み応答を確認しました。マスク時の確認を加えた[現在の試験プログラム](results/linux-sbi-verilator-masked.json)では MTIP が 3 回立ち上がり、4,491,947 サイクルで終了しました。Linux の診断は 4,405,865 サイクルで S モードの `0x80200000` に入り、カーネルの初期メッセージを出力しました。これらは Verilator の測定値です。リセット時の数え方により、命令ログとテストベンチのカウンタに 1 サイクルの差があります。

### Verilator で Linux のシェルまで完走

**2027年1月1日、Verilator の Linux がリセットからシェルの応答まで完走しました。** `mtime` を 10 クロックに 1 進める設定で、PID 1 が `LINUX_PID1_OK` を出力し、BusyBox のシェルが UART から送った 2 つのコマンドに応答しました。RTL と RAM は kirimasim 用に準備したものです。Verilator の結果なので、[M8～M10](PLAN.ja.md#linux) の合格には数えません。[実行記録](results/linux-verilator.json)

| 観測点 | サイクル |
| --- | ---: |
| S モードの `0x80200000` を実行 | 4,405,865 |
| `Linux version` の出力 | 8,036,120 |
| `SCSI subsystem initialized` の出力 | 151,760,778 |
| `Key type .fscrypt registered` の出力 | 580,719,978 |
| U モードの最初の命令 | 585,710,525 |
| `LINUX_PID1_OK` の出力 | 585,885,466 |
| `uname -m` に対する `riscv64` の出力 | 590,616,368 |
| `SOC_OK_237134` の出力 | 592,915,568 |
| 最後のプロンプトの書き込み応答と終了 | 593,075,197 |

シミュレーションの実時間は 8,150 秒（約 2 時間 16 分）でした。ほかの処理も動いている Mac での値です。タイマー割り込みは 4,984 回です。設定した時点で期限を過ぎていたのは 1 回だけで、遅れは 33 tick（3.3 µs）でした。`tools/linux_diagnostic.py` の判定に合格しています。カーネル入口のレジスタと、予期しないトラップの有無は、この実行では照合していません。

命令ログは展開すると約 26 GB になるため、`trace_hart_0.dasm.zst` に圧縮して保存しました。`--check-only` で再判定するには、展開した `trace_hart_0.dasm` が必要です。

### タイマー割り込みで Linux の診断が停止

**1 クロックに 1 進むタイマーでは、Verilator の Linux がタイマー割り込みの処理から抜け出せなくなりました。** 同じ RAM で `mtime` だけを 10 クロックに 1 進める設定に変えると、起動はその先まで進みました。表の 2 つの実行はどちらも途中で終了し、U モードの命令には達していません。[両実行の記録](results/linux-verilator-timer.json)

| 観測点（サイクル） | 1 クロックに 1 | 10 クロックに 1 |
| --- | ---: | ---: |
| `Linux version` の出力 | 8,036,120 | 8,036,120 |
| `VFS: Disk quotas` の出力 | 97,911,258 | 92,576,766 |
| `SCSI subsystem initialized` の出力 | 209,038,084 | 151,760,778 |
| `Initialise system trusted keyrings` の出力 | なし | 197,492,944 |
| 命令ログの最後 | 365,675,926 | 270,215,359 |

カーネルは 1 ms ごとにタイマー割り込みを要求します。DTB の周波数は 10 MHz なので、1 クロックに 1 進む設定では 10,000 クロックごとです。実際の割り込み間隔は約 30,600 クロックに延び、処理が周期に追いついていませんでした。

- 222,462,445 サイクル以降、初めて実行するアドレスはありませんでした。この間の割り込み 4,133 回のうち 2,636 回は、次の期限を設定した時点ですでに期限を過ぎていました。
- 2 億 4,000 万サイクル以降に S モードで実行した 37,654,809 命令のうち、割り込み処理以外は 10 命令でした。10 クロックに 1 進む設定では、21,377,011 命令のうち 20,143,011 命令でした。

この結果を受けて、10 クロックに 1 進む設定を Linux の試験だけに採用しました。[共通の設定](../sim/cva6/config.svh)では `CVA6_TIMER_DIV10` を指定したときだけ有効になり、SBI、M7a、xv6 の試験は変わりません。プリプロセス後のソースは、上の表の実験で使ったものと一致しています。kirimasim では小さなテストベンチで 10 クロックごとに 1 進むことを確認しました。その後、Verilator では[この設定でシェルまで完走](#verilator-で-linux-のシェルまで完走)しました。2 億 7,000 万サイクルまでの UART とタイマーの記録は、表の実験と一致しています。この設定での Linux の起動は、kirimasim では未確認です。

### 実行時間の目安

kirimasim 0.7.5 の速度は VM が毎秒約 230 サイクル、native がコンパイル込みで毎秒約 500 サイクルでした。いずれもほかの試験と並行して測った値です。この速度なら、VM の 72 時間で約 5,900 万サイクル、native の 7 日間で約 3 億サイクル進みます。Verilator では PID 1 の出力まで約 5 億 8,600 万サイクル、シェルの応答まで約 5 億 9,300 万サイクルかかりました。**同じサイクル数を kirimasim で進めるには、native で約 14 日、VM で約 30 日かかる計算で、どちらも既定の上限では足りません。**

kirimasim 0.7.6 の VM は、[SBI タイマー試験](#kirimasim-での-sbi-タイマー試験)でコンパイルを含めて毎秒約 450 サイクルでした。この速度なら 72 時間で約 1 億 1,700 万サイクル進み、シェルの応答までは約 15 日です。ほかの処理も動いている Mac での値なので、0.7.5 との差がすべて版の違いによるとは限りません。0.7.6 の native は測っていません。native の速度は [Issue #9](https://github.com/kurochan001/kirimasim-riscv-soc/issues/9) で測り直す予定です。

native の命令ログは 440 万サイクルで約 730 MB でした。同じ割合なら、シェルの応答までに約 98 GB になります。

### 実行中のネイティブ試験を延長する

`build/cva6/linux/inputs.json` の作成後に `make rtl-linux-native` を実行すると、準備済みの入力を照合し、`build/cva6/linux-native/` で独立したネイティブ試験を開始します。RAM とシードは共通で、シェルの応答確認用の番号は毎回変えます。既存の試験は上書きしません。初期上限はコンパイル込みで 7 日間です。開始時は `NATIVE_LINUX_SECONDS` で指定できます。空き容量が 25 GiB を下回るとネイティブ試験を停止します。進捗は `make linux-status` で確認できます。

実行中に `python3 tools/linux_native.py --extend-to 864000` を実行すると、元の開始時刻から**通算 10 日間**に延長できます。CPU のリセットは不要です。上限の短縮は受け付けません。サイクル数の上限と、別に実行中の VM 版の試験は変わりません。
