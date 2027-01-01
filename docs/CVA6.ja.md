# CVA6 の実行手順と記録

[English](CVA6.md) · [開発計画](PLAN.ja.md#cva6) · [構成図](ARCHITECTURE.ja.md#cva6)

## M7a-1　初回フェッチ

macOS または Linux で Git、Python 3.12、[kirimasim](https://github.com/kurochan001/kirimasim#building) を用意します。必要に応じて実行ファイルのパスを `KIRIMASIM` に指定します。`make m7a-1` または `python3 tools/cva6.py all` を実行します。初回フェッチの試験にはファームウェアとクロスコンパイラは不要です。

| Python の工程 | `build/cva6/` 以下での処理 |
| --- | --- |
| `fetch` | [固定したファイル](../rtl/cva6/sources.toml)を `source/` に取得し、SHA-256 を検査 |
| `build` | 入力を `design/` にコピーし、下記の変更を適用。`rtl.f` と `build.json` を作成 |
| `run` | 準備したファイルを検査し、kirimasim を実行。`fetch/events.log`、`stderr.log`、`run.json` を保存。ホストの制限時間は既定で 180 秒 |
| `check` | ハッシュと AXI 読み出しを検査し、`fetch/result.json` を作成 |

[テストベンチ](../sim/cva6/fetch_tb.sv)は[上流の RV64 Linux 用構成](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv)で hart 0 を起動します。シミュレーション用に `FpgaEn=0` を指定します。M/S/U、Sv39、PMP 8 エントリ、命令キャッシュ 16 KiB、データキャッシュ 32 KiB の構成です。SRAM は動作モデルを使い、リセットを 8 クロック保持します。AXI 読み出しアドレスを受理すると、データを返す前に停止します。4,096 クロック以内に `0x80000000` を先頭とする 8 バイト × 2 ビートの要求が来ることを検査します。先行する書き込みは失敗です。

[2027-01-01 の実測](results/cva6-m7a-1.json)では、kirimasim 0.7.5、VM、4 値、seed 0 でリセット解除後 260 サイクル目にアドレスを受理しました。`ARLEN=1`、`ARSIZE=3` でした。ここでは RTL 展開と初回要求を確認しました。命令確定、RAM アクセス、OS 起動は別試験です。定数比較、成立しないシーケンス、表示書式の警告は診断ログに残ります。

別途 native の seed 73 で実行すると、初回コンパイル中にホスト側の 180 秒制限に達しました。`python3 tools/cva6.py run --tier native --seed 73 --wall-limit 900` と `python3 tools/cva6.py check` で再試行し、コンパイル込み 336.5 秒で VM の seed 0 とイベントログが一致しました。

## 取得元と変更点

- [CVA6 の一覧](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/Flist.cva6)と [HPDcache の一覧](https://github.com/openhwgroup/cv-hpdcache/blob/84793b6b6729e889f042b9f96d8a3df907843029/rtl/hpdcache.Flist)から RTL 241 ファイルを使用します。ヘッダー 13 個、[CVFPU](https://github.com/openhwgroup/cvfpu/tree/355c388ed0899643d41194aed22d3bd2c09e84b3) とその[除算器](https://github.com/pulp-platform/fpu_div_sqrt_mvp/tree/86e1f558b3c95e91577c41b2fc452c86b04e85ac)、下記パッチも固定しています。上流のファイルは Solderpad および Apache の表示を保持したまま別途取得します。
- [CVA6 指定の HPDcache パッチ](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/verif/patches/hpdcache-bufferable-attribute.patch)のうち RTL 用の変更を適用し、bufferable 属性を追加します。単体テストベンチ向けの変更は除きます。
- `utils_macros.svh` の `$fatal` に、診断文字列より前の引数として数値 1 を追加します（IEEE 1800-2023 §20.10）。アサーション失敗時に実行を停止する動作は維持します。

## M7a-2　RV64 の固定試験

`make m7a-2` または `python3 tools/cva6.py all --case hello64` で実行します。`build`、`run`、`check` でも `--case hello64` を指定できます。RV64I と LP64 に対応した RISC-V ELF GCC を `RISCV_CC` で指定します。未指定時は `riscv64-elf-gcc`、`riscv64-unknown-elf-gcc` の順に探します。

[ファームウェア](../firmware/cva6/hello64.S)はシフトと加算で下位 32bit からの桁上がりを発生させます。`0x1234567800000001` を `0x80002000` に格納し、フェンス後に読み戻して上下の値を検査します。[AXI モデル](../sim/cva6/hello64_tb.sv)は `0x80000000` から 64 KiB の RAM、読み出しバースト 1 件と整列した全幅の単一ビート書き込み 1 件を同時に扱えます。診断出力 `0x10000000` と終了レジスタ `0x10000008` はこの試験専用です。終了書き込みへの応答まで確認します。部分書き込み、アトミック操作、プラットフォームの UART は別工程です。

[2027-01-01 の VM 3 回分](results/cva6-m7a-2.json)は同じイメージ、seed 0、4 値、シミュレーション 1 スレッド、波形なしです。`build/cva6/hello64/` のイベントログと命令確定ログは全回一致しました。RAM への書き込みは 304、読み出しは 311 サイクル目でした。M モードで 46 命令が確定し、`HELLO64` と改行を出力、484 サイクル目に終了コード 0 を確認しました。最後の確定 PC は `0x800000b8` でした。終了時点で評価中のプロパティが 5 件あり、アサーションの網羅性は未確認です。

| 回 | RAM 初期化 | 実行時間 | サイクル/秒 | 最大 RSS（バイト） |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1.87 ms | 2.444 秒 | 198.05 | 382337024 |
| 2 | 1.38 ms | 2.783 秒 | 173.91 | 382418944 |
| 3 | 1.92 ms | 2.699 秒 | 179.31 | 382369792 |

RAM 読み込みの前後、リセット解除、終了時に標準出力をフラッシュし、受信時刻をホストの単調時計で記録します。シミュレータの起動時間には RTL 処理を含みます。JSON にはファームウェアのビルド、起動、RAM 初期化、リセット、実行の各時間を分けて保存します。パイプやスケジューリングの遅延が影響します。Apple M5 Max で別の native コンパイルを並行実行した条件の中央値は 179.31 サイクル/秒でした。M7a-7 では同じイメージと区間を使います。短い測定なので OS の起動時間は推定しません。

## M7a-3　メモリと AXI の検査

[ホスト側試験](../tests/test_cva6.py)では、[イメージ配置処理](../tools/rv64.py)に対し、隣接領域、範囲外、ゼロ初期化領域を含む重なりを検査しました。固定試験は引き続き実行可能な 1 セグメントを 64 KiB に配置します。起動時に配列容量を検査し、上流の構成関数で RAM の先頭と末尾、診断用レジスタ 2 か所の実行・キャッシュ属性を確認します。[実測](results/cva6-memory.json)では、M7a-2 と同じイメージと命令確定履歴で合格しました。確認範囲は指定アドレスの設定値です。キャッシュの動作と投機的な MMIO 読み出しの抑止は未検証です。

上流のキャッシュ用パッチは親の Git 作業ツリーを探索せずに適用し、変更対象の RTL 11 ファイルの適用後の内容を照合します。Git が成功を返した場合も適用漏れを検出できます。

`make m7a-3` または次の 2 試験を実行します。`all` の代わりに `fetch`、`build`、`run`、`check` も指定できます。CPU 試験には RV64IA 対応 GCC を使います。

```sh
python3 tools/cva6.py all --case burst
python3 tools/cva6.py all --case memory
```

[試験用メモリ](../sim/cva6/axi_ram.svh)は整列した INCR 転送を 1 件ずつ受け付け、書き込みデータを独立に 1 ビート保持します。[ホスト側の参照モデル](../tools/axi_check.py)は受理した転送からアドレスを再計算し、バイト単位で更新します。ID、最終ビート、応答、RAM の実値と照合し、CPU のロードとアトミック操作は命令確定ログの結果とも照合します。SC の成否と AMO が返す更新前の値は [RISC-V A 拡張の Zalrsc・Zaamo 節](https://docs.riscv.org/reference/isa/unpriv/a-st-ext.html)、排他書き込みと AXI アトミック操作の選択は [HPDcache の接続回路](https://github.com/openhwgroup/cv-hpdcache/blob/84793b6b6729e889f042b9f96d8a3df907843029/rtl/src/utils/hpdcache_mem_to_axi_write.sv#L68-L104)に基づきます。

[2027-01-01 の実測](results/cva6-m7a-3.json)では kirimasim 0.7.5、VM、4 値で、各試験の seed 0 と 73 のイベントが一致しました。

- [単体試験](../sim/cva6/burst_tb.sv)では RAM 末尾に 4 ビートずつ 2 回書き込み、毎回 4 ビートを読み戻しました。最初はデータ先行、次はアドレス先行で、2 回目のストローブは `aa`、`81`、`00`、`3c` です。読み出し応答は計 20 クロック、書き込み応答は計 6 クロックの待機中も安定し、66 サイクルで完了しました。
- [CPU 試験](../firmware/cva6/memory.S)ではバイト、半ワード、ワードの各書き込みで `0xdeadbeefbbccaa88` を作りました。最初の SC は 0 を返して `0x1ffffffff` を格納しました。2 回目の LR の予約をテストベンチで取り消すと、SC は 1 を返し、値は変化しませんでした。`amoadd.d` は `0x1ffffffff` を返して `0x200000001` を格納し、`amoswap.d` はその加算結果を返して元の混合値に戻しました。70 命令が確定し、607 サイクルで終了コード 0 を確認しました。

対象は単一の予約、64bit のアトミック加算と交換、上記の転送です。他の AMO と複数 hart のコヒーレンシは未検証です。上流の命令トレーサーでストアのアドレスキューが空という警告が出ました。アドレスとデータは AXI 転送と RAM の直接観測、レジスタ結果は命令確定ログで照合しました。終了時に評価中のプロパティは 5 件です。

## M7a-4　特権モード

`make m7a-4` は共通の例外入口を使う試験と、下記の回避策で入口を分ける試験を順に実行します。[ファームウェア](../firmware/cva6/privilege.S)は M・S モードで同じ直接モードの例外入口を使い、例外前の特権レベル、原因、例外 PC を確認します。[ホスト側](../tools/privilege_check.py)は命令が完了したモード、例外原因の読み出し、AXI 転送を照合します。根拠は [Machine ISA の例外委譲と物理メモリ保護](https://docs.riscv.org/reference/isa/priv/machine.html)および [Supervisor ISA の例外関連 CSR と SRET](https://docs.riscv.org/reference/isa/priv/supervisor.html) です。

[2027-01-01 の記録](results/cva6-m7a-4.json)は kirimasim 0.7.5 の 4 値 VM で取得しました。各ケースでシード 0 と 73 のイベントと命令完了ログが一致しました。

- **共通入口は合格**。189 命令、980 サイクルで正常終了しました。MRET で S、SRET で U に移りました。S からの `mstatus` と U からの `sstatus` の読み出しはそれぞれ S で原因 2 を記録しました。U は `0x80002000` を読み書きできました。`0x80004000` を読むと S で原因 5 が発生し、`stval` は同じアドレスを示しました。禁止した 4 KiB ページに対する AXI 読み出しはありませんでした。U と S の環境呼び出しはそれぞれ S と M に届き、原因は 8 と 9 でした。
- **回避策なしで入口を分けると失敗**。`python3 tools/cva6.py all --case split` で `stvec` の宛先だけを 8 バイトずらします。最後に完了した PC は S からの `mstatus` 読み出し直前の `0x800000b8`、最後の RAM 記録はサイクル 450 の `0x101` でした。4,665 ns で `kirima-comb-not-converged`（component 23）が発生し、停止しました。合格条件は共通入口と同じです。

どちらも終了時に 5 件のプロパティ判定が保留中でした。

### 例外入口の選択

[単独の再現コード](../sim/cva6/vector_repro.sv)は組み合わせ回路を 2 つ使います。一方は選択結果を保存するときに読み出します。もう一方は最初のアドレスを代入し、条件に応じて 2 番目の値で上書きします。値が異なる場合、保存が無効でも kirimasim 0.7.5 は 2 ns で収束せず停止します。2 番目のコマンドでは条件分岐で片方だけを代入し、4 ns で正常終了します。

```sh
kirimasim --single-unit --top=vector_repro --timescale=1ns/1ps --tier=vm --state=4 --seed=0 sim/cva6/vector_repro.sv
kirimasim --single-unit --top=vector_repro --timescale=1ns/1ps --tier=vm --state=4 --seed=0 +define+VECTOR_MUX sim/cva6/vector_repro.sv
```

`python3 tools/cva6.py all --case split --vector-mux` はケース別の作業ディレクトリにコピーを作り、[直接モードの例外入口の選択](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/csr_regfile.sv#L3159-L3166)に同じ変更を適用します。実行ツールは変更前後の SHA-256 を照合し、差し替えたファイル一覧を記録します。デバッグと割り込みの上書き処理は残します。オプションを省くと元の CSR ファイルを使います。シミュレータ本体は変更していません。

[回避策を使った両ケース](results/cva6-m7a-4-mux.json)はシード 0 と 73 で合格しました。共通入口のイベントと命令完了ログは元の記録と一致しました。別々の入口では 181 命令を完了し、原因 2、2、5、8、9 を記録して 970 サイクルで終了コード 0 を返しました。共通入口で回避策を試すには `--case privilege --vector-mux` を指定します。

## M7a-5　Sv39

`make m7a-5` は実行許可の対照試験と命令ページフォルト試験を順に実行します。個別に実行するには `python3 tools/cva6.py all --case mmu-exec` と `python3 tools/cva6.py all --case mmu` を使います。[ファームウェア](../firmware/cva6/mmu.S)と[ホスト側の検査](../tools/privilege_check.py)は [Supervisor ISA の Sv39、SFENCE.VMA、scause の各節](https://docs.riscv.org/reference/isa/priv/supervisor.html)に基づきます。

[2027-01-01 の実行記録](results/cva6-m7a-5-cvxif.json)は kirimasim 0.7.5 の 4 値 VM で取得しました。各ケースでシード 0 と 73 のイベントと命令完了ログは一致しました。両イメージの差は仮想アドレス `0x40003000` に対応する末端のページ表エントリの実行許可ビットだけです。

- **実行許可は合格**。113 命令、876 サイクルで正常終了しました。S モードで `0x40000000` を読むと物理アドレス `0x80003000` の値 `0x1111` が返りました。`0x80008000` のエントリを更新して `sfence.vma` を実行すると、同じ仮想アドレスから `0x80004000` の値 `0x2222` が返りました。無効ページの読み出しと読み取り専用ページへの書き込みで原因 13 と 15 が発生し、ハンドラが例外アドレスと PC を照合しました。物理アドレス `0x80005000` にある復帰命令を `0x40003000` で実行し、S から環境呼び出しを行いました。終了時に 5 件のプロパティ判定が保留中でした。
- **実行禁止も合格**。124 命令、936 サイクルで正常終了しました。S モードで原因 13、15、12 を記録し、命令ページフォルトでは `stval` と `sepc` がともに `0x40003000` でした。禁止した物理ページへの AXI 読み出しはなく、移動先の命令も完了していません。SRET で復帰先に移り、S からの環境呼び出しが M に届きました。終了時に 5 件のプロパティ判定が保留中でした。

### 初回に停止した原因

[修正前の試験](results/cva6-m7a-5.json)はサイクル上限に達しました。デコード段には原因 12 と全ビットがゼロの命令が届きましたが、[圧縮命令のインターフェース](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/cvxif_compressed_if_driver.sv#L47-L57)がテストベンチで 0 に固定した `compressed_ready` を待ち続けていました。[CV-X-IF の compressed と issue の各節](https://docs.openhwgroup.org/_/downloads/openhw-group-core-v-xif/en/latest/pdf/#page=21)では、要求への応答と命令の実行を引き受けるかどうかを別の信号で表します。[共通テストベンチ](../sim/cva6/core.svh)で応答可能とし、すべての実行依頼を拒否するよう修正しました。ファームウェアのイメージ、CPU 設定、固定した RTL は同じです。

## M7a-6　時刻読み出し

`make m7a-6-time` または `python3 tools/cva6.py all --case rdtime` で [M7a-6](PLAN.ja.md#cva6) の時刻読み出しを検査します。タイマ割り込みの中継、PLIC、UART は個別の試験が必要です。

CLINT のベースを `0x02000000` に置き、[ACLINT の CLINT 対応表と MTIMER レジスタ](https://github.com/riscvarchive/riscv-aclint/blob/main/riscv-aclint.adoc)に沿って `mtime` を `0x0200bff8` に配置しました。64 ビットの単発読み出しを受け付け、AXI アドレスを受理した時点の値を応答まで保持します。テスト用のカウンタは 2³² から始まり、毎クロック 1 ずつ進みます。タイマの 64 KiB はキャッシュ対象外で、非冪等領域に設定します。この試験では読み出し経路だけを実装しました。

[ファームウェア](../firmware/cva6/rdtime.S)は S モードへ移る前に `mcounteren.TM` を有効にし、読み戻します。根拠は [Machine ISA のカウンタ許可とマシンタイマの各節](https://docs.riscv.org/reference/isa/priv/machine.html)です。S は `rdtime a0` の前後で MMIO から時刻を読みます。この命令位置で不正命令例外が起きると、M は `mtime` を `a0` に読み込み、`mepc` を 4 進めて MRET で復帰します。[検査ツール](../tools/privilege_check.py)はイメージ内の命令、バスで受理した 6 回の読み出しと命令完了時の値、RAM に書いた 2 回の結果、復帰直後の PC を確認します。エミュレーションの対象はこの試験命令に限定しています。

[2027-01-01 の記録](results/cva6-m7a-6-time.json)は kirimasim 0.7.5 の 4 値 VM、シード 0 と 73 で取得しました。2 回とも `0x80000084` で原因 2 の例外が M に届き、S の `0x80000088` に復帰しました。最後に S からの環境呼び出しを M が原因 9 で受けました。両実行とも 92 命令、625 サイクルで正常終了し、5 件のプロパティ判定が保留中でした。

| 回 | S の直前値 | M の返却値 | S の直後値 |
| --- | ---: | ---: | ---: |
| 1 | 4294967676 | 4294967736 | 4294967762 |
| 2 | 4294967794 | 4294967826 | 4294967848 |

上流のメモリ属性を使った対照試験では、命令完了ログは同じでしたが、サイクル 490 に余分な読み出しが 1 回ありました。非冪等領域の設定でこの転送は消えました。発行のきっかけとなったパイプライン内部の事象は未特定です。

## M7a-6　タイマ割り込みの中継

`make m7a-6-timer` または `python3 tools/cva6.py all --case timer --vector-mux` を実行します。[タイマ試験](../firmware/cva6/timer.S)では M と S のハンドラを分け、[例外入口の回避策](#例外入口の選択)を使います。ハート 0 の 64 ビット `mtimecmp` は `0x02004000` に配置し、リセット時に全ビットを 1 にします。`mtime >= mtimecmp` の間はタイマ割り込み入力を 1 にします。両レジスタの整列した単発読み出しと比較レジスタへの 64 ビット書き込みが対象です。`mtime` の書き換えは対象外です。

`SstcEn=0` では M が `mip` の STIP を設定・解除できます。根拠は [Machine ISA の割り込みレジスタとマシンタイマの各節](https://docs.riscv.org/reference/isa/priv/machine.html)です。M は時刻を読んで 240 ティック後を期限に設定します。MTIP を受けたら時刻を検査し、比較レジスタを最大値に戻して STIP を設定します。S は割り込みを記録し、環境呼び出しで M に STIP の解除と次の期限設定を依頼します。3 回目は解除だけを行います。S は毎回 SRET の直前に STIP が消えたことを確認します。

[2027-01-01 の実行記録](results/cva6-m7a-6-timer.json)は kirimasim 0.7.5 の 4 値 VM で取得しました。シード 0 と 73 の AXI と命令完了ログが一致しました。ホストは受理した転送から期限を再計算し、タイマ入力の変化 6 回、割り込み原因、S の保留ビット、RAM に記録した回数を照合しました。どちらも 492 命令を完了し、サイクル 1,645 で終了コード 0 を返しました。終了時に 5 件のプロパティ判定が保留中でした。

| 回 | 比較値の反映 | MTIP 発生 | M の時刻読み出し | MTIP 解除 |
| --- | ---: | ---: | ---: | ---: |
| 1 | 420 | 648 | 684 | 699 |
| 2 | 844 | 1072 | 1094 | 1107 |
| 3 | 1214 | 1442 | 1464 | 1477 |

## M7a-6　PLIC、UART と投機的読み出し

`make m7a-6-io` でデバイス 2 件、`make m7a-6` で M7a-6 の全 4 件を実行します。個別のコマンドは `python3 tools/cva6.py all --case plic --vector-mux` と `python3 tools/cva6.py all --case uart` です。[ファームウェア](../firmware/cva6/io.S)は S モードで各試験を実行します。[デバイスモデル](../sim/cva6/io_devices.svh)は 1 割り込み源と 1 個の S コンテキスト、または受信 1 バイトと即時送信のポーリング UART を扱います。シリアルのビットタイミング、FIFO、複数の割り込み源の調停は未検証です。

- **PLIC** はベース `0x0c000000`、割り込み源 10、コンテキスト 1 を使います。しきい値を優先度と同じ値から 0 に下げます。ハンドラは割り込みビットが立った原因 9 を確認し、`0x0c201004` から ID 10 を取得します。同じ ID を書いて完了させ、SEIP の解除を確認します。根拠は PLIC の[メモリマップ](https://docs.riscv.org/reference/plic/plic-memory-map.html)、[取得](https://docs.riscv.org/reference/plic/v1.0.0/plic-claims.html)、[完了](https://docs.riscv.org/reference/plic/plic-completion.html)の各節です。
- **UART** は [TL16C550C のレジスタ一覧](https://www.ti.com/lit/ds/symlink/tl16c550c.pdf#page=23)に従い、`0x10000000` からバイト単位でアクセスします。分周値 1、8N1 に設定し、`0x4b` を送信してから `0xa5` を 1 回だけ受信し、同じ値を送り返します。回線状態は `0x61` から `0x60` に変わります。

読み出しに副作用のあるレジスタごとに、キャッシュ対象外と非冪等の両属性を確認します。`0x80000200` の分岐で `0x80000204` の読み出しを飛ばします。[ホスト側](../tools/io_check.py)は飛ばす命令がデコード段に届いたこと、誤予測を検出して `0x8000020c` に移ったこと、飛ばした命令が完了しなかったことを検査します。正しい経路では RAM に `0x55` を書き、フェンスを実行してからデバイスを読みます。バスの転送順序、書き込みレーン、副作用、命令完了時の値を照合しました。RAM への記録前に ID や受信データの読み出しはありませんでした。

[2027-01-01 の測定](results/cva6-m7a-6-io.json)は kirimasim 0.7.5 の 4 値 VM で実行しました。各ケースでシード 0 と 73 のバスと命令完了ログが一致しました。両ケースとも終了コード 0 で、5 件のプロパティ判定が保留中でした。

| 試験 | 誤予測経路のデコード | 経路修正 | RAM 記録 | デバイス読み出し | 終了 | 完了命令数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PLIC | 535 | 536 | 560 | 570 | 666 | 90 |
| UART | 459 | 460 | 488 | 498 | 575 | 69 |

## M7a-7　共通基盤の速度測定

`make m7a-7` は最小構成と共通基盤を交互に 3 回ずつ実行します。共通基盤だけを 1 回試すには `python3 tools/cva6.py all --case platform` を使います。[測定ツール](../tools/cva6_perf.py)は[初回のイメージと命令完了ログ](results/cva6-m7a-2.json)のハッシュ、シミュレータ、状態数、RTL 版、シード、構成ごとのイベントログの再現性を照合して中央値を求め、`build/cva6/performance.json` に出力します。

[共通基盤](../sim/cva6/platform_tb.sv)には AXI RAM、タイマ、PLIC、UART を載せ、周辺機器の 3 領域を非冪等に設定します。初回と同じイメージを使うため、`0x10000000` への 64 ビット書き込みは診断出力、バイトアクセスは UART とします。周辺機器の機能は M7a-6 で個別に検査し、ここでは機器を搭載した状態で固定試験の所要時間を測りました。

[2027-01-01 の結果](results/cva6-m7a-7.json)は Apple M5 Max、macOS 27.3、kirimasim 0.7.5、4 値 VM、シード 0、シミュレーション 1 スレッド、波形なしの条件で順次取得しました。6 回とも `HELLO64` を出力し、同じ 46 命令を完了して終了コード 0 を返しました。実行時間はリセット解除から診断終了の書き込み応答までです。表の各列は 3 回の中央値です。

| 構成 | ファームウェアのビルド | RAM 初期化 | サイクル数 | 実行時間 | サイクル毎秒 | ピーク RSS（バイト） |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 最小 | 37.13 ms | 1.77 ms | 484 | 0.649 秒 | 745.63 | 382500864 |
| 共通 | 36.36 ms | 1.91 ms | 496 | 0.683 秒 | 726.65 | 381812736 |

速度の範囲は 681.63～762.22 と 715.74～749.34 サイクル毎秒で重なります。短い測定区間はホストのスケジューリングに左右されます。初回の M7a-2 はネイティブコンパイルと並行していたため、構成間の比較には今回の対の測定を使います。カーネル起動時間の推定には使えません。
