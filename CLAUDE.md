# kirimasim-riscv-soc 引き継ぎメモ

2027-01-02（日本時間）時点。基準は [main の 79a3d71](https://github.com/kurochan001/kirimasim-riscv-soc/commit/79a3d71c896b61b2689627784882b578de3c5962)。この時点で GitHub と同期済み。ローカルの `make ci` は 69 件合格、GitHub Actions の CI と AI policy も成功。

**kirimasim 上の CVA6 で RV64 Linux の先頭命令まで確認し、依頼どおり停止した。OpenSBI のタイマー試験（M8）は kirimasim 0.7.6 で `SBI_TIMER_OK` まで完走し、計画の条件をすべて確認した。** Linux と xv6 のシェル応答は共に kirimasim では未確認。長時間試験と QEMU は停止中で、次の実行依頼までは保存ログを使う。実行先は手元の Mac で、別環境の ChatGPT 自動タスクは再開しない。

## 最初に確認すること

[AI 開発方針の原文](AI_POLICY.md)（[日本語](AI_POLICY.ja.md)）、[開発計画](docs/PLAN.ja.md)、[README の起動画面](README.ja.md#64bit-linux-の起動状況)を参照。[Ibex / FreeRTOS の M0～M6](docs/IBEX.ja.md) と [CVA6 の M7a-1～7](docs/CVA6.ja.md) は実行記録あり。未完了の Issue は下記の 3 件。

この Mac ではリポジトリ直下で以下を実行できる。シミュレーションは起動しない。

```sh
git status -sb
git log -1 --oneline
export PYTHON="$(uv python find --offline 3.12)"
export KIRIMASIM="$PWD/../kirimasim/build/release/src/driver/kirimasim"
test -x "$KIRIMASIM" && "$PYTHON" --version
make ci
make linux-status
```

`make ci` はリポジトリ検査と単体テスト。`make linux-status` は保存ログも表示するため、表示だけで実行中と判断しない。`build/` は Git 管理外で、この Mac に残っている。別のクローンでは [Linux の実測記録](docs/results/linux-kernel-entry.json)と [UART 出力全文](docs/results/linux-kirimasim-uart.txt)を参照する。

## [#7](https://github.com/kurochan001/kirimasim-riscv-soc/issues/7)　RV64 Linux

最終目標はリセットから UART 経由で BusyBox シェルを操作すること。M8 のタイマー試験は完走し、利用者の判断で #7 の M8 を合格とした。残りは M9 と M10。xv6 のディスク検査は Linux の前提条件に含まれない。

| 実行環境 | 確認した範囲 |
| --- | --- |
| kirimasim 0.7.5、native、4 状態、seed 0 | OpenSBI v1.10 の `mret` が 4,405,852 サイクル。4,405,866 サイクルで Linux 6.18.71 の先頭命令 `0x5a4d` が S モードの `0x80200000` で確定。引き渡し時は `a0=0`、`a1=0x82200000`、`satp=0`。 |
| [kirimasim 0.7.6](docs/results/linux-sbi-kirimasim.json)、VM、4 状態、seed 0 | `make rtl-sbi` が 4,491,947 サイクルで正常終了。タイマー割り込み 2 回、マスク時の保留解除、`SBI_TIMER_OK` を確認。[命令ログとの照合](docs/LINUX.ja.md#kirimasim-での-sbi-タイマー試験)では Verilator と 3,801,355 命令が一致。実時間 13,359.3 秒。 |
| [kirimasim の main `5b50a2ec9`](docs/results/linux-native-speed.json)、native、4 状態、seed 0 | 10 クロックに 1 の設定で、同じ 4,405,866 サイクルに Linux の先頭命令が確定。引き渡し時のレジスタと UART 出力も 0.7.5 の実行と一致。並行アサーションの違反は 0 件。 |
| [QEMU](docs/results/linux-qemu.json) | PID 1、BusyBox、`uname -m`、毎回変える番号への応答、次のプロンプトまで確認。README のシェル画面はこの環境で撮影した。kirimasim の図は OpenSBI の UART ログ抜粋。 |
| Verilator | [専用試験](docs/results/linux-sbi-verilator.json)でタイマー割り込み 2 回と `SBI_TIMER_OK` を確認。[マスク時の確認を加えた版](docs/results/linux-sbi-verilator-masked.json)も 4,491,947 サイクルで `SBI_TIMER_OK`。[Linux の試験](docs/results/linux-verilator.json)は 585,885,466 サイクルで `LINUX_PID1_OK` を出力し、593,075,197 サイクルで[シェルの応答まで完走](docs/LINUX.ja.md#verilator-で-linux-のシェルまで完走)。 |

**Linux の試験では `mtime` を 10 クロックに 1 進める**（`CVA6_TIMER_DIV10`）。1 クロックに 1 進む以前の設定では、Verilator の Linux が 222,462,445 サイクル以降、[タイマー割り込みの処理だけで停止](docs/LINUX.ja.md#タイマー割り込みで-linux-の診断が停止)した。上の完走は 10 クロックに 1 の設定による。この設定の kirimasim は [native でカーネル入口まで](docs/LINUX.ja.md#実行時間の目安)進み、その先は未確認。SBI、M7a、xv6 の試験は 1 クロックに 1 のまま。

前回の native 実行は Apple M5 Max でコンパイルと停止処理を含め 8,781.4 秒。監視処理がカーネル入口を検出して `SIGTERM` を送った。最後の完全な命令ログは 4,405,998 サイクル。`result.json` の `simulation error or timeout` はシェル試験の終了判定で、実際は `returncode=-15`、`host_timeout=false`。先頭命令は次のコマンドで再確認できる。

```sh
grep -B 4 -m 1 '^1 0x0000000080200000 ' build/cva6/linux-native/trace_hart_0_commit.log
```

### 次の検証と合格条件

1. **M8**　`make rtl-sbi`（VM、既定上限 24 時間）。[試験プログラム](firmware/linux/sbi.S)と `build/cva6/sbi/` のログで DTB、SBI 版、時刻の進行、割り込み 2 回、再設定後の保留解除と通常処理への復帰を照合し、UART の `SBI_TIMER_OK` を確認する。計画にある「マスクの有無にかかわらず保留ビットが解除されること」も含め、0.7.6 で確認済み。
2. **M9**　[Linux の試験手順](docs/LINUX.ja.md)に沿い、早期コンソール、Sv39、通常 UART、タイマー、U モードの [PID 1](firmware/linux/init.c) による `LINUX_PID1_OK` を順に確認する。現状は DTB 経由の外部 initramfs。計画の組み込み方式は未検証。
3. **M10**　`uname -m` に対する独立行 `riscv64` と、毎回変える番号を含む `SOC_OK_<番号>` の完全一致行、各応答後のプロンプトを確認する。入力エコーは除外し、再ビルド後もリセットから連続実行で再現する。[判定処理](tools/linux_rtl.py)と[計画の全条件](docs/PLAN.ja.md#linux)を照合してから #7 を閉じる。

## [#6](https://github.com/kurochan001/kirimasim-riscv-soc/issues/6)　M7b の xv6

[起動、タイマー、ページ権限、RAM ディスクの試験](docs/XV6.ja.md)は完了。シェル試験は途中停止。保存済みの `build/cva6/xv6-shell/` では 1,341,071 サイクル目に U モードの PC `0xbc` を観測した。UART 送信は `xv6 kernel is booting` と改行の計 24 バイト、受信は 0 バイト。[停止時点の `init`](docs/XV6.ja.md#途中停止した試験の到達点) は `open("console")` の失敗後に `mknod` を終え、2 回目の `open` を処理中だった。処理は進んでおり、次は再試験で最初のプロンプトまで確認する。

```sh
grep -m 1 ' U ' build/cva6/xv6-shell/trace_hart_0.log
grep -E '^IO (tx|rx) ' build/cva6/xv6-shell/events.log
```

再試験は `make m7b-shell`（既定 24 時間、600 万サイクル）。終了後は `make m7b-shell-check` で再判定できる。`init` が `sh` を起動し、`echo XV6_OK` の入力エコーに続いて独立行 `XV6_OK`、次のプロンプト、最後の UART 書き込み応答まで[検証](tools/xv6_shell_check.py)できたら #6 を閉じる。

## [#9](https://github.com/kurochan001/kirimasim-riscv-soc/issues/9)　native の速度の再測定

2027-01-02 に測定を終えた。[kirimasim#486](https://github.com/kurochan001/kirimasim/issues/486) の修正（kirimasim の main の `5b50a2ec9`）を含む native は、アサーションありで毎秒約 3,010 サイクル、シェルまで約 2.3 日の計算。[測定記録](docs/results/linux-native-speed.json)と[条件ごとの速度](docs/LINUX.ja.md#実行時間の目安)を参照。カーネル入口に着いた実行は、途中から別のテストと重なって毎秒約 680 サイクルに落ちたため、見積もりには重なる前の平均を使った。

[結果と提案は #9 に報告済み](https://github.com/kurochan001/kirimasim-riscv-soc/issues/9#issuecomment-8303494934)。次の 3 点は利用者の決定待ちで、決まるまで `make rtl-linux-native` は始めない。

- 長時間試験を始めるか。速度は 7 日の上限に収まる計算。
- 並行アサーションを残すか。提案は残す案。外すと約 1.2 日の計算だが、途中の違反を検出できない。
- 命令ログの置き場所。空きを約 120 GiB 確保するか、圧縮しながら書く。kirimasim は名前付きパイプにもログを書けるが、起動処理に圧縮の機能はまだない。Verilator の同じ区間の命令ログは zstd で約 1.5 GB だった。

## ほかのリポジトリに発行した Issue

このリポジトリで得た知見をもとに、2027-01-02 に 6 件を発行した。同日 19 時 38 分の時点で、どれも未完了で返信はない。

- [kirimasim#487](https://github.com/kurochan001/kirimasim/issues/487)　帰還ループの収束を実行後の値で判定する提案。[例外入口の回避策](docs/CVA6.ja.md#例外入口の選択)に関係する。
- [kirimasim#488](https://github.com/kurochan001/kirimasim/issues/488)　並行アサーションをコンパイル時に除くオプション。
- [kirimasim#489](https://github.com/kurochan001/kirimasim/issues/489)　チェックポイントの定期保存と終了時の保存。
- [kirima-lint#9](https://github.com/kurochan001/kirima-lint/issues/9)　KL-RTL-056 の対象を 2 ビット以上の選択信号と kirimasim 0.7.6、native に広げる。
- [kirima-meta#26](https://github.com/kurochan001/kirima-meta/issues/26)　`check_ai_policy.py` にブランチ名を渡したときのエラー表示。
- [kirimasim-bench#2](https://github.com/kurochan001/kirimasim-bench/issues/2)　並行アサーションを有効にした計測項目。

[kirimasim#486](https://github.com/kurochan001/kirimasim/issues/486) の修正は kirimasim の main に入ったが、Issue は未完了のまま。修正を含む公開版が出たら、`speed/` の手元ビルドから切り替える。

## 長時間試験を再実行する前に

- kirimasim 0.7.6 は `build/kirimasim-0.7.6/kirimasim-0.7.6-macos-arm64/bin/kirimasim` にある。`../kirimasim/build/release/` は 0.7.5。0.7.6 の VM は毎秒約 340～450 サイクルで、Linux のシェルまで約 15～20 日の計算。#486 の修正は 0.7.6 に入っていない。修正を含む release ビルドは `build/cva6/speed/src-after/build/release/src/driver/kirimasim` にある。
- シェルまでは Verilator で約 5 億 9,300 万サイクル。修正を含む native なら既定の 7 日に収まる計算だが、ほかのテストと重なった速度では約 10 日かかるので、実行中は重いビルドやテストを避ける。VM は既定の 72 時間では足りない。native の命令ログはシェルまでで約 98 GB になる見込みで、2027-01-02 の空きは 18 時 12 分に約 58 GiB、19 時 38 分に約 38 GiB と変動が大きい。開始直前に `df -g .` で確かめる。25 GiB を下回ると停止するので、先に空きを増やすかログを圧縮する。[実行時間とログ容量の目安](docs/LINUX.ja.md#実行時間の目安)を確認する。
- 既存の `build/cva6/{sbi,linux,linux-native,xv6-shell}/` に前回の入力・ログ・結果がある。対象のプロセスが停止済みであることを確認し、再実行する試験のディレクトリを別名で退避する。同じ試験の多重起動や `build/` の一括削除は避ける。
- `make rtl-linux`（VM、既定 72 時間）は入力生成後に実行も開始する。`make rtl-linux-native`（既定 7 日）は既存の `build/cva6/linux/inputs.json` と対応ファイルを照合するため、**native だけを再試験する場合は `linux/` を残し、`linux-native/` のみを退避**する。今の `linux/` は 10 クロックに 1 の設定で作った入力だけで、そこでは未実行。同じ入力の写しを使った速度の測定とカーネル入口までの実行は `speed/` にある。以前の設定の記録は `linux-one-clock/` と `diagnostic/linux-one-clock/` にある。`sbi/` はマスク時の確認を加えた 0.7.6 の実行、`sbi-0.7.6-first/` は追加前に完走した記録、`sbi-0.7.5/` は途中で停止した 0.7.5 の記録。Verilator の追加前の記録は `diagnostic/sbi-first/` にある。native は空き容量が 25 GiB を下回ると停止する。
- [native の起動処理](tools/linux_native.py)はリセットからシェルまで進む。前回のカーネル入口での停止には別の監視処理を使った。`--extend-to` は実行中の期限延長専用。進捗は `"$PYTHON" tools/linux_status.py --follow` で確認できる。
- 測定時は CPU 構成、各リビジョン、イメージのハッシュ、実行設定、サイクル、実時間、最後に確認した事象、未確認項目を残す。QEMU、Verilator、kirimasim の結果を分ける。
- 商用 EDA とその出力は使用しない。実装セッションに GPL/LGPL ソースや非公開情報を持ち込まない。AI 支援を受けたコミットには実際のツール名とモデルの版を `Assisted-by: <tool>:<model and version>` 形式で記載する。AI 名義の `Co-Authored-By` は使わない。
