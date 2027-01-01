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
