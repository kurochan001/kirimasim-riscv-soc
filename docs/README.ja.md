# ドキュメント一覧

[プロジェクト概要](../README.ja.md) · [English](README.md)

最初に [SoC の構成](ARCHITECTURE.ja.md)で命令フェッチから割り込みまでを追うと、[開発計画](PLAN.ja.md)の各試験で何を観測するかが分かります。[リポジトリの検査](CI.ja.md)、[Ibex](IBEX.ja.md) と [CVA6](CVA6.ja.md) の実行手順を用意しています。

| 目的 | 読む場所 | 分かること |
| --- | --- | --- |
| Ibex の最初の命令を調べる | [RV32 の構成](ARCHITECTURE.ja.md#ibex) | ELF のアドレス、RAM のワード番号、命令ポートの対応 |
| FreeRTOS で割り込みを確認する | [M2～M6](PLAN.ja.md#freertos) | 低優先度タスクの実行中に高優先度タスクが再開する条件 |
| xv6 と Linux の起動経路を比べる | [RV64 の構成](ARCHITECTURE.ja.md#cva6) | M モードからの直接起動と OpenSBI 経由の起動の違い |
| Linux カーネルの実行記録を読む | [kirimasim の実測](LINUX.ja.md#kirimasim-でのカーネル実行開始) | OpenSBI から先頭命令への移行、停止理由、警告 |
| Linux 起動成功を判定する | [M8～M10](PLAN.ja.md#linux) | PID 1 の自己検査、シェル応答、入力エコーの除外 |
| 実行が進まない原因を絞る | [FAQ](FAQ.ja.md) | 最後の出力から次に調べる信号やレジスタを選ぶ方法 |
| 用語を確認する | [用語集](GLOSSARY.ja.md) | hart、Sv39、PLIC、DTB などと検証箇所の関係 |
| 実行時間を評価する | [性能](PLAN.ja.md#性能) · [Linux の目安](LINUX.ja.md#実行時間の目安) | 公開測定の対象、RV64 の速度、シェルまでの日数とログ容量 |
| 使ってよいツールを確かめる | [オープンソースツール](OPEN_SOURCE_TOOLS.ja.md) | 認められた用途、合否に数えない結果、ソースの扱い |

変更を提出する前に、[CI と検査手順](CI.ja.md)、[AI 開発方針](../AI_POLICY.ja.md)、[ライセンス原文](../LICENSE)と[日本語の参考訳](../LICENSE.ja.md)を確認してください。
