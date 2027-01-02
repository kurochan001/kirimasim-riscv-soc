# kirimasim-riscv-soc

本プロジェクトの開発に AI を利用しています。人が仕様と変更の採否を判断します。[AI 開発方針 第 1.1 版](AI_POLICY.ja.md)

[ドキュメント一覧](docs/README.ja.md) · [構成図](docs/ARCHITECTURE.ja.md) · [開発計画](docs/PLAN.ja.md) · [CI と検査手順](docs/CI.ja.md) · [FAQ](docs/FAQ.ja.md) · [用語集](docs/GLOSSARY.ja.md) · [English](README.md)

[![CI](https://github.com/kurochan001/kirimasim-riscv-soc/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kurochan001/kirimasim-riscv-soc/actions/workflows/ci.yml?query=branch%3Amain)
[![AI 方針の検査](https://github.com/kurochan001/kirimasim-riscv-soc/actions/workflows/ai-policy.yml/badge.svg?branch=main)](https://github.com/kurochan001/kirimasim-riscv-soc/actions/workflows/ai-policy.yml?query=branch%3Amain)
[![Apache-2.0 WITH LLVM-exception](https://img.shields.io/badge/license-Apache--2.0%20WITH%20LLVM--exception-blue)](LICENSE)

[![Ibex M0–M6 確認済み](https://img.shields.io/badge/Ibex-M0--M6%20verified-276749)](docs/PLAN.ja.md)
[![RV64 Linux カーネル実行開始を確認](https://img.shields.io/badge/RV64%20Linux-kernel%20entry%20observed-276749)](docs/LINUX.ja.md#kirimasim-でのカーネル実行開始)
[![対象シミュレータ kirimasim](https://img.shields.io/badge/simulator-kirimasim-1f497d)](https://github.com/kurochan001/kirimasim)
[![Ibex RV32 の目標は FreeRTOS](https://img.shields.io/badge/Ibex%20RV32%20target-FreeRTOS-276749)](docs/PLAN.ja.md#freertos)
[![CVA6 RV64 の目標は xv6 と Linux](https://img.shields.io/badge/CVA6%20RV64%20targets-xv6%20%2B%20Linux-1f497d)](docs/PLAN.ja.md#linux)

### 商用シミュレータおよびその他の商用EDAツールの取り扱い

商用製品のライセンス契約では、リバースエンジニアリング、競合製品の開発を目的とした利用、比較・評価結果の公開などが制限されている場合があります。

本プロジェクトでは、ライセンス契約への抵触を防ぎ、開発の独立性と検証の再現性を確保するため、個々の製品のライセンス条件にかかわらず、以下の行為を禁止します。

- 本プロジェクトの開発・調査・比較・検証を目的として、商用シミュレータやその他の商用EDAツールを実行すること
- これらの製品との動作・性能・実行結果の比較
- リバースエンジニアリングや内部動作の調査
- 上記の行為を第三者に依頼すること
- これらの製品の出力や診断情報を利用・投稿すること

第三者が取得した結果や、匿名化した抜粋・要約も禁止の対象です。ファイルの添付や外部リンクによる共有も禁止します。

実装や検証の根拠には、公開された規格・仕様、自作の最小再現例、解析解、独立した参照モデル、[プロジェクトが認めたオープンソースツール](docs/OPEN_SOURCE_TOOLS.ja.md)を使用してください。

## プロジェクトの概要

最終目標は、[kirimasim](https://github.com/kurochan001/kirimasim) で **CVA6 の RTL を動かし、64bit Linux を起動して UART 経由でコマンドを実行すること**です。

**kirimasim で CVA6 が Linux 6.18.71 の先頭命令を実行しました。** 2027年1月1日の試験では、OpenSBI から制御が移り、4,405,866 サイクル目に S モードで `0x80200000` の命令が確定しました。カーネルへの移行を確認して停止したため、初期化の完了、PID 1 の起動、シェルの応答は kirimasim では未確認です。[実行記録と警告](docs/LINUX.ja.md#kirimasim-でのカーネル実行開始) · [ログ抜粋と実行条件](docs/results/linux-kernel-entry.json)

2027年1月2日には、[Linux 用のタイマー設定](docs/LINUX.ja.md#タイマー割り込みで-linux-の診断が停止)でも同じサイクルで先頭命令に到達しました。シェルの応答までは [native で約 2.3 日の見込み](docs/LINUX.ja.md#実行時間の目安)です。これは、0.7.6 に入っていない [kirimasim#486](https://github.com/kurochan001/kirimasim/issues/486) の修正を使い、ほかの重い処理を止めた場合の計算です。同じ RTL と RAM の内容を使った Verilator は[シェルの応答まで完走](docs/LINUX.ja.md#verilator-で-linux-のシェルまで完走)しましたが、この結果は合格に数えません。

Ibex M0～M6 と CVA6 M7a-1～M7a-7 を kirimasim で確認しました。Ibex で FreeRTOS の割り込み、タスク間通信、UART の復帰を検査し、UVM と SVA で応答を照合しました。CVA6 は 64bit 値を RAM に書いて読み戻し、`HELLO64` を出力しました。[xv6 カーネル](docs/XV6.ja.md)の起動メッセージも確認しました。xv6 のシェル応答は未確認です。

- [Ibex の実行手順と記録](docs/IBEX.ja.md)に沿って、`make regress` で M0～M3、`make m4 m5 m6` で通信と故障注入を実行できます。
- [CVA6 の実行手順と記録](docs/CVA6.ja.md)に沿って、`make m7a-1` で初回フェッチ、`make m7a-2` で RV64 の固定試験、`make m7a-3` で AXI バースト、部分書き込み、アトミック操作を検査できます。`make m7a-4` は特権レベルの遷移と PMP を検査します。例外入口を分けた試験には[シミュレーション上の回避策](docs/CVA6.ja.md#例外入口の選択)を使います。`make m7a-5` は Sv39 の再マッピングと命令・読み出し・書き込みのページフォルトを検査します。`make m7a-6` では時刻取得、タイマ中継、PLIC、UART を検査します。`make m7a-7` で最小構成と共通基盤を比較します。
- `make m7b-build` で [xv6 カーネルと RAM ディスク](docs/XV6.ja.md)を作成できます。 `make m7b-banner` で kirimasim 上の xv6 の最初の UART 出力を検査します。カーネルの単体試験は `make m7b-timer` と `make m7b-permissions` です。

### 64bit Linux の起動状況

**kirimasim 0.7.6 で、CVA6 と OpenSBI のタイマー試験（M8）が `SBI_TIMER_OK` を出力しました。** タイマー割り込みを 2 回受け、どちらも元の処理に戻っています。割り込みをマスクしたまま次の期限を設定しても、保留が解除されることを確認しました。

<img src="docs/images/kirimasim-rv64-sbi-timer.png" width="640" alt="kirimasim 0.7.6 の UART 出力の抜粋。OpenSBI v1.10 のロゴ、SBI 3.0、移行先 0x80200000 と S モードに続き、最後に SBI_TIMER_OK を表示">

保存した [UART 出力](docs/results/linux-sbi-kirimasim-uart.txt)の抜粋を端末風に描画した画像です。Linux は読み込んでいません。[確認した内容](docs/LINUX.ja.md#kirimasim-での-sbi-タイマー試験) · [実行記録](docs/results/linux-sbi-kirimasim.json)

Linux の起動は、次の段階まで確認しています。

| kirimasim · CVA6 RTL でカーネルの実行開始 | QEMU · BusyBox シェルでコマンド実行 |
| --- | --- |
| ![kirimasim の UART ログ抜粋。OpenSBI v1.10 が移行先 0x80200000 と S モードを表示](docs/images/kirimasim-rv64-opensbi.svg) | ![QEMU 上の BusyBox シェルで riscv64、Linux 6.18.71-0-lts、PID 1 を確認し、最後に SOC_OK_786632 と次のプロンプトが表示された画面](docs/images/qemu-rv64-linux-shell.png) |
| 保存した [UART 出力](docs/results/linux-kirimasim-uart.txt)の抜粋です。OpenSBI が示した移行先で Linux の先頭命令が実行されたことを[命令確定ログ](docs/results/linux-kernel-entry.json)で確認しました。 | [QEMU での起動試験](docs/LINUX.ja.md#qemu-でのソフトウェア試験)で撮影した仮想シリアルコンソールです。`uname -m` が `riscv64` を返し、次の `#` プロンプトが表示されました。 |

QEMU のシェルは `make linux-console` で操作できます。

## 手元で実行できる検査

Git と Python 3.12 を用意し、リポジトリのルートで実行します。

```sh
python3 tools/local_ci.py
```

日英のリンク、ライセンス、AI 方針、工程の対応、[Ibex の計算例](docs/ARCHITECTURE.ja.md#ibex)を検査します。イメージ生成と合否判定の単体テストも含みます。RTL シミュレーションは別に実行します。[検査内容と失敗時の対処](docs/CI.ja.md)

## 何ができれば合格か

| 段階 | 確認する動作 |
| --- | --- |
| [M0～M1 · Ibex](docs/PLAN.ja.md#ibex) | ファームウェアが `HELLO` を出力して終了します。続く試験ではタイマ割り込みを処理し、元の処理に復帰します。 |
| [M2～M6 · FreeRTOS](docs/PLAN.ja.md#freertos) | 優先度に応じたタスク切り替え、タスク間通信、UART 応答を検証します。 |
| [M7 · CVA6 と xv6](docs/PLAN.ja.md#cva6) | RV64 の単一 hart で特権モードとページングを検証し、xv6 のシェルでコマンドを実行します。 |
| [M8～M10 · Linux](docs/PLAN.ja.md#linux) | OpenSBI から Linux に制御を渡し、initramfs から PID 1 を起動します。BusyBox のシェルで `riscv64` と UART から送った要求への応答を確認します。 |

## 工程の依存関係

色は kirimasim での確認状況を表します。緑は確認済み、茶色は一部だけ確認、灰色の破線は未確認です。残っている確認は、M7b がシェルの応答、M9 がカーネルの初期化から PID 1 の起動までです。QEMU と Verilator の結果は含みません。

```mermaid
flowchart TD
    I["M0–M1 · Ibex RV32<br/>✓ 確認済み"] --> F["M2–M5 · FreeRTOS<br/>✓ 確認済み"]
    F --> V["M6 · UVM / SVA<br/>✓ 確認済み"]
    I --> R["M7a-1〜2 · RV64 最小構成と初回測定<br/>✓ 確認済み"]
    R --> C["M7a-3〜7 · RV64 共通基盤と再測定<br/>✓ 確認済み"]
    C --> X["M7b · xv6<br/>一部確認"]
    C --> S["M8 · OpenSBI<br/>✓ 確認済み"]
    S --> K["M9 · Linux kernel<br/>一部確認"]
    K --> B["M10 · BusyBox shell<br/>未確認"]
    classDef done fill:#276749,stroke:#1c4532,color:#ffffff
    classDef partial fill:#975a16,stroke:#5f370e,color:#ffffff
    classDef todo fill:#4a5568,stroke:#a0aec0,color:#ffffff,stroke-dasharray:5 3
    class I,F,V,R,C,S done
    class X,K partial
    class B todo
```

M7a の [RV64 共通基盤](docs/PLAN.ja.md#cva6)上で、xv6 と Linux の試験を独立して進められます。今回の Linux 試験では外部 initramfs をデバイスツリー経由で渡しました。計画にあるカーネル組み込み方式は未検証です。

[Ibex の再現手順](docs/IBEX.ja.md)を用意しています。[合否判定と回帰試験](docs/PLAN.ja.md#検証)、[既存の性能測定の適用範囲](docs/PLAN.ja.md#性能)も参照してください。

## ライセンス

本プロジェクトの独自のコードと文書には [Apache-2.0 WITH LLVM-exception](LICENSE) を適用します。[日本語の参考訳](LICENSE.ja.md)を用意しています。外部の CPU RTL、OS、ツール、イメージにはそれぞれの配布条件が適用されます。
