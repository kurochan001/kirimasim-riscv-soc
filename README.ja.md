# kirimasim-riscv-soc

[開発計画](docs/PLAN.ja.md) · [English](README.md) · [Development plan](docs/PLAN.md)

最終目標は、[kirimasim](https://github.com/kurochan001/kirimasim) で **CVA6 の RTL を動かし、64bit Linux を起動して UART 経由でコマンドを実行すること**です。まず小規模な Ibex で、タイマ割り込みによって FreeRTOS の実行タスクが切り替わることを確認します。

**現在は計画段階です。** このリポジトリにはまだ SoC 本体、ファームウェアのビルド環境、起動実績はありません。以下はすべて未達の目標です。

## 何ができれば合格か

| 段階 | 確認する動作 |
| --- | --- |
| [M0～M1 · Ibex](docs/PLAN.ja.md#ibex) | ファームウェアが `HELLO` を出力して終了します。続く試験ではタイマ割り込みを処理し、元の処理に復帰します。 |
| [M2～M6 · FreeRTOS](docs/PLAN.ja.md#freertos) | 優先度に応じたタスク切り替え、タスク間通信、UART 応答を検証します。 |
| [M7 · CVA6 と xv6](docs/PLAN.ja.md#cva6) | RV64 の単一 hart で特権モードとページングを検証し、xv6 のシェルでコマンドを実行します。 |
| [M8～M10 · Linux](docs/PLAN.ja.md#linux) | OpenSBI から Linux に制御を渡し、initramfs から PID 1 を起動します。BusyBox のシェルで `riscv64` と UART から送った要求への応答を確認します。 |

## 工程の依存関係

```mermaid
flowchart TD
    I["M0–M1 · Ibex RV32"] --> F["M2–M5 · FreeRTOS"]
    F --> V["M6 · UVM / SVA"]
    I --> C["M7a · CVA6 RV64 + Sv39"]
    C --> X["M7b · xv6"]
    C --> S["M8 · OpenSBI"]
    S --> K["M9 · Linux kernel"]
    K --> B["M10 · BusyBox shell"]
```

番号は着手順の目安です。RV64 基盤の M7a が通れば、xv6 と Linux は独立して進められます。Linux の初期ファイルシステムはカーネルに組み込みます。

最初の作業は [M0 の立ち上げ手順](docs/PLAN.ja.md#ibex)です。[合否判定と回帰試験](docs/PLAN.ja.md#検証)、[既存の性能測定の適用範囲](docs/PLAN.ja.md#性能)も参照してください。
