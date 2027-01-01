# Ibex の実行手順と記録

[English](IBEX.md) · [開発計画](PLAN.ja.md#ibex) · [構成図](ARCHITECTURE.ja.md#ibex)

## M0 を再現する

macOS または Linux で Python 3.12、[kirimasim](https://github.com/kurochan001/kirimasim#building)、RV32I / ILP32 対応の RISC-V ELF GCC と同梱の nm を用意します。Make は省略できます。GCC は `riscv64-elf-gcc`、`riscv64-unknown-elf-gcc` の順に探します。PATH にない場合は `KIRIMASIM` と `RISCV_CC` に実行ファイルの絶対パスを指定します。

```sh
make m0
# Python から同じ一連の試験を実行
python3 tools/ibex.py all
```

| 工程 | Make | Python | 確認内容 |
| --- | --- | --- | --- |
| 取得 | `make fetch` | `python3 tools/ibex.py fetch` | 37 個の RTL の SHA-256。初回は GitHub から取得。手元のファイルを使う場合は `IBEX_SOURCE` に RTL が直接入ったディレクトリを指定 |
| ビルド | `make build` | `python3 tools/ibex.py build` | ELF の形式、ロード範囲、エントリ、スタックを検査。起動処理のゼロクリアを試すため、イメージの BSS 領域を 0xa5 で初期化 |
| 実行 | `make run` | `python3 tools/ibex.py run` | バス単体とファームウェア 3 種を実行してログを保存 |
| 判定 | `make check` | `python3 tools/ibex.py check` | 前回のログを検査し、失敗があれば終了コード 1 を返す |

出力先は `build/ibex/<試験名>/` です。`events.log` は命令確定時の PC、特権モード、MMIO とトラップを記録し、`stderr.log` はシミュレータの診断を保存します。判定後の `console.log` は文字出力だけを含みます。`result.json` に実行条件、イメージのハッシュ、観測結果、判定、経過時間、最大 RSS を保存します。経過時間はシミュレータ起動とコンパイルを含みます。再実行すると同じ試験のファイルを更新します。

単独実行例は `python3 tools/ibex.py all --case spin --tier vm --seed 0 --cycles 2048` です。ホストの制限時間は既定で試験ごとに 180 秒です。`--wall-limit` で変更できます。ホスト側の時間切れは常に試験失敗です。

## M0 の実測

2027-01-01、macOS arm64、kirimasim 0.7.5（6a1240968549）、4 値、seed 0、GCC 16.2.0。Ibex は単一 hart、RV32M と書き戻し段を無効にし、リセット解除後から数えました。バス単体は VM、CPU は native です。[実行記録](results/ibex-m0.json)

| 試験 | 観測 | 判定 |
| --- | --- | --- |
| bus | 両ポートの連続要求、バイト書き込み、範囲外アクセス、終了と同時のフェッチへの応答を確認 | PASS |
| hello | 103 サイクルで `HELLO` と改行、終了コード 0 | PASS |
| nonzero | 52 サイクルで終了コード 7 | PASS |
| spin | 2047 サイクル目までループ命令が確定し、2048 で打ち切り | PASS |

CPU の 3 試験はいずれも最初のフェッチが `0x00100080`、応答が `0x00040117` で、RAM 自己検査を通過しました。[負例の判定](PLAN.ja.md#負例の判定)には予定した失敗の証拠が必要です。

## 出典

[W2 の一覧](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2-coremark.toml)から RTL 項目を[固定](../rtl/ibex/sources.toml)し、テストベンチの接続とクロックゲートを参考にしました（kirimasim-bench Authors、Apache-2.0 WITH LLVM-exception）。[OpenROAD 収録版](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/404977691e8496126a607dba4398b91b5a770326/flow/designs/src/ibex)は lowRISC contributors の Ibex 77d80100 を Verilog に変換したものです。[Apache-2.0](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/404977691e8496126a607dba4398b91b5a770326/flow/designs/src/ibex/LICENSE) が適用されます。RTL は無改変で取得し、リポジトリに同梱しません。

## M1 の割り込み試験

`make m1` または `python3 tools/ibex.py all --suite m1` で同じ環境を使います。工程別に実行する場合は Python の `build`、`run`、`check` に `--suite m1` を付けます。ファームウェアは RV32I + Zicsr、ILP32 です。

- `timer_bus` は、リセット直後の比較値、下位ワードの桁上がり、比較時刻の前後 1 クロックと一致時、再設定中の割り込み線を検査します。`mtime` はクロックごとに 1 進み、上下いずれかのワードを書き込んだクロックでは書き込みが優先されます。
- `timer` は先頭 128 バイトにベクタを置き、`ecall` の次の命令への復帰を確認します。`mtime` の下位を `0xfffffffb` に設定し、上位・下位・上位の読み出し中に桁が上がると再試行します。割り込みのマスク中に最初の期限を迎え、解除してから 3 回のタイマ割り込みを処理し、1～150 の総和が 11325 であることを検査します。

[2027-01-01 の M1 記録](results/ibex-m1.json)では、M0 と同じツール、4 値、seed 0 で両試験が合格しました。タイマ要求は 183 サイクル目、マスク解除は 237、タイマ割り込みの受理は 240、403、566、最後の `mret` は 626 です。`TIMER_OK` と改行を出力し、1270 で終了コード 0 を確認しました。CPU 試験は VM の seed 73 でも native の seed 0 とイベントログが一致しました。判定は事象の順序を使い、これらのサイクル数は固定しません。

## M2・M3 の FreeRTOS 試験

`make m2 m3` を実行します。Python では `python3 tools/ibex.py all --suite m2` を実行し、続けて `--suite m3` でも実行します。短い回帰試験 `make regress` は M0～M3 の全 9 試験を実行します。リポジトリ検査の `make ci` はオフラインで利用できます。

初回は [FreeRTOS-Kernel](https://github.com/FreeRTOS/FreeRTOS-Kernel/tree/0218bddf1ed7eee464ebfa432f73781d2030312d) の MIT ライセンスと無改変のソースを [固定リスト](../firmware/ibex/freertos/sources.toml)に従って取得します。`build/ibex/kernel/<revision>/LICENSE.md` に利用条件を保存します。[設定](../firmware/ibex/freertos/FreeRTOSConfig.h)は M モードの単一 hart、RV32I + Zicsr、ILP32、静的割り当て、ISR スタック 256 ワードです。タイマを 1 MHz、tick を 500 Hz とし、2,000 サイクルごとに期限が来ます。

[2027-01-01 の記録](results/ibex-m2-m3.json)は M0 と同じツール、native、4 値、seed 0 です。

| 試験 | 観測と判定 |
| --- | --- |
| M2 `task` | 最初のタスクが `vTaskDelay(2)` 後に tick の進行を確認。`TASK_OK` と改行を出力し、19,282 サイクルで正常終了 |
| M3 `preempt` | 優先度 2 の A が 2 tick ずつ待機。優先度 1 の B は自発的に CPU を返さず、カウンタを更新。A は 21,680、25,679、29,679 サイクル目に再開し、毎回保存値と B の進捗を確認。`PREEMPT_OK` と改行を出力し、29,793 で正常終了 |
| M3 `blocked` | 同一の RAM イメージでタイマ割り込み線を遮断。19,298 で要求が発生し、A は再開せず、B のカウンタは 6,009 まで進行。60,000 で予定どおり打ち切り |

M3 は 2 つのイメージの SHA-256 を照合します。負例は A の待機、要求の発生、制限直前の B の進捗をすべて必要とします。ホスト側の時間切れは不合格です。

## M4 のタスク間通信

`make m4` または `python3 tools/ibex.py all --suite m4` を使用します。[ファームウェア](../firmware/ibex/freertos/ipc.c)で API の戻り値と共有データを検査します。ホストでは命令確定 PC を ELF シンボルと照合し、タスク間の処理順と切り替え時の `ecall` を確認します。

[2027-01-01 の実測](results/ibex-m4.json)は M3 と同じ環境です。3 試験とも終了コードは 0 でした。

| 試験 | 確認内容 | 終了サイクル |
| --- | --- | ---: |
| `queue` | 容量 3 のキューに異なる値を 3 件送り、満杯時は追加を拒否。FIFO 順と各受信後の残数を検査。空の状態で 2 tick 待ってタイムアウト | 24,527 |
| `semaphore` | 空のバイナリセマフォで待機。送信側の通知で受信側が起床し、共有値を確認。再取得は失敗 | 19,328 |
| `mutex` | 低優先度タスクの所有中は高優先度タスクが即時取得できず、待機に入る。所有者の優先度が 1 から 2 に上がり、解放後は 1 に戻る。両者の所有区間を検査 | 23,784 |

## M5 の UART と外部割り込み

`make m5` または `python3 tools/ibex.py all --suite m5` を実行します。[UART](../rtl/ibex/uart.sv) は 8N1、下位ビットから順に 1 ビット 8 クロックで転送します。[テストベンチ](../sim/ibex/uart_driver.svh)はピン上でシリアル信号を送信・復号します。診断用の文字出力は `0x20000` に残しています。

| 32bit 単位のアクセス | 動作 |
| --- | --- |
| `0x20020` | 受信バイトの読み出しと送信バイトの書き込み。空の読み出しと送信中の書き込みはエラー |
| `0x20024` | bit 0 は未読データあり、bit 1 は送信可能。bit 2 のオーバーラン、bit 3 のフレーミングエラーは各ビットに 1 を書いて解除 |
| `0x20028` | bit 0 で受信割り込みを有効化。受信バイトの読み出しで割り込みを解除 |

[2027-01-01 の実測](results/ibex-m5.json)では両試験が合格しました。バス単体で短いノイズ、停止ビット異常、エラーの個別解除と不正アクセスを確認しました。CPU 試験では[割り込みハンドラ](../firmware/ibex/freertos/uart.c)が受信バイトをキューに入れ、即時切り替えを要求しました。起床したタスクが `P` に対して `OK` と改行を送信しました。受信割り込みを無効にして `!` と `#` を連続送信すると、先着の `!` を保持して `#` を破棄しました。オーバーラン解除と割り込みの再設定後、`?` に `A` と改行を返しました。外部割り込みは 18,760 と 21,686 サイクル目、終了コード 0 は 22,771 でした。native の seed 0 と VM の seed 73 で CPU のイベントログが一致しました。

## M6 の UVM・アサーション・カバレッジ

`make m6` または `python3 tools/ibex.py all --suite m6` を実行します。[取得処理](../tools/uvm_source.py)が [Accellera UVM 2020.3.1](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544) の SHA-256 を照合し、SystemVerilog ソースと Apache-2.0 ライセンスを `build/uvm/` に展開します。3 試験とも同じ FreeRTOS イメージを使い、VM で `UVM_NO_DPI` を指定します。

[UVM モニタとスコアボード](../sim/ibex/verification.svh)がシリアル送受信と UART データレジスタへの書き込み・読み出し応答を照合します。リセットと実行終了はテストベンチが制御します。4 本のアサーションで、両ポートそれぞれの要求受理時と未受理時の次クロックの応答を検査します（IEEE 1800-2023 §16.12）。故障注入では CPU に届く応答の有効信号を変更します。独立した手続き型のモニタも同じ信号を検査します。

[2027-01-01 の記録](results/ibex-m6.json)は 4 値、seed 0 です。

| 試験 | 要求する証拠 | 観測結果 |
| --- | --- | --- |
| `verify` | M5 の動作、バスの応答件数、スコアボード、カバレッジの一致 | 命令応答 21,555 件、データ応答 3,819 件、送信 5 バイト、受信 3 バイト、オーバーラン 1 回、不一致なし。22,774 サイクルで終了コード 0 |
| `drop` | データ応答を 1 回抑止 | 12 サイクル目の欠落を両方で検出。`d_response` だけが 1 回失敗 |
| `duplicate` | データ応答を空きサイクルで 1 回繰り返す | 13 サイクル目の重複を両方で検出。`d_idle` だけが 1 回失敗 |

負例 2 件は指定した故障が 1 回検出された場合に限り合格です。`build/ibex/<試験名>/coverage.json` に各試験のカバレッジを保存します。`verify` では命令確定時の PC を使い、受信割り込みの有効・無効、優先度、受信タスクの待機状態を 3 か所で記録しました。各タスクは自身の優先度を検査し、低優先度タスクは受信タスクの待機も検査します。選定した 6 つのビンはすべて観測しました。終了時に次クロックを待つプロパティが 2 件ありましたが、受理された要求への応答は全件確認できました。
