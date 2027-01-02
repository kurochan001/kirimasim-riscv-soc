# kirimasim-riscv-soc が認めているオープンソースツールと用途

[English](OPEN_SOURCE_TOOLS.md) · [README](../README.ja.md) · [AI 開発方針](../AI_POLICY.ja.md)

合否は、kirimasim で実行した RTL の観測とホスト側の検査で判定します。期待する動作は、公開された ISA と特権仕様、OS の起動手順、自作の試験プログラムから決めます。ほかのシミュレータやエミュレータの出力は期待値にしません。

表では最低要件（≥）、固定版、動作確認例を区別します。ツールは記載した用途に限って使います。

| ツール | 認められている用途 | 利用条件と制限 | 根拠 |
| --- | --- | --- | --- |
| kirimasim | Ibex と CVA6 の RTL を、ファームウェア、xv6、Linux のイメージとともに実行し、M0～M10 の合否を判定します。 | kirimasim の版、実行モード、seed、入力のハッシュ、実行コマンドを結果に記録します。実行記録の 0.7.5、0.7.6、速度測定に使った開発版（`5b50a2ec9`）は動作確認例で、固定版ではありません。 | [Ibex の手順](IBEX.ja.md) · [CVA6 の手順](CVA6.ja.md) · [Linux の記録](LINUX.ja.md#kirimasim-でのカーネル実行開始) |
| Accellera UVM | M6 で、UVM のモニタとスコアボードにより UART の応答を照合します。 | 固定版 2020.3.1（`78c06547`）の SHA-256 を照合して `build/uvm/` に展開し、ソースは変更しません。 | [M6 の手順](IBEX.ja.md#m6-の-uvmアサーションカバレッジ) · [uvm_source.py](../tools/uvm_source.py) |
| QEMU（`qemu-system-riscv64`） | `virt` マシンで OpenSBI、Linux、BusyBox のシェルを動かし、RTL の試験の前にソフトウェアの経路を確かめます。 | ネットワークとホストのディスクは接続しません。結果は M8～M10 の合格に数えず、kirimasim の期待値にもしません。 | [QEMU での試験](LINUX.ja.md#qemu-でのソフトウェア試験) · [記録](results/linux-qemu.json) |
| Verilator | kirimasim 用に準備した同じ RAM と端末入力で Linux の起動を再生し、停止箇所を診断します。 | 入力のハッシュを照合し、別の作業場所で実行します。結果は M8～M10 の合格に数えず、kirimasim の期待値にもしません。記録の 5.054 は動作確認例です。 | [Verilator での診断](LINUX.ja.md#verilator-での診断) |
| RISC-V 用 GCC・nm・objcopy、LLVM・LLD、dtc、GNU Make、Perl、ホストの gcc | ファームウェア、FreeRTOS、xv6、Linux のイメージと DTB を作ります。 | 取得する RTL、OS、パッケージは版とハッシュを固定します。Linux のイメージでは、取得元、ツールの版とハッシュを `build.json` に記録します。 | [Ibex](IBEX.ja.md#m0-を再現する) · [xv6](XV6.ja.md#イメージの作成) · [Linux](LINUX.ja.md#qemu-でのソフトウェア試験) |
| Python ≥ 3.12、unittest、Git | ローカル CI、固定版の取得、結果の判定と単体テストを実行します。 | 単体テストは合成した入力で判定処理を確かめるもので、RTL の試験の代わりにはしません。 | [CI と検査手順](CI.ja.md) · [local_ci.py](../tools/local_ci.py) |

## 一覧にない用途とソースコードの扱い

一覧にないツールや用途は、名前、版、目的、根拠にしたい情報を添えて事前に[保守者に確認](https://github.com/kurochan001/kirimasim-riscv-soc/issues/new)してください。CI で使用した実績だけで、出力を期待値の根拠にはできません。

ツールの実行許可はソースの閲覧や移植の許可を含みません。Linux と BusyBox は配布元のバイナリパッケージを使い、実装担当には GPL・LGPL のソースを渡しません。[商用 EDA ツールの制限と承認手順](../AI_POLICY.ja.md)に従ってください。
