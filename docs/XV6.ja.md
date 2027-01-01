# CVA6 で動かす xv6

[English](XV6.md) · [開発計画](PLAN.ja.md#cva6) · [共通基盤](CVA6.ja.md)

## イメージの作成

Python 3.12、Git、GNU Make、Perl、ホストの C コンパイラ `gcc`、RV64GC 対応の RISC-V ELF GCC を用意して `make m7b-build` を実行します。必要に応じて `PYTHON` と `RISCV_CC` を設定します。[ビルド処理](../tools/xv6.py)は初回に [xv6-riscv の固定版 fa2ddcb](https://github.com/mit-pdos/xv6-riscv/tree/fa2ddcb7ca87a77af579380a6eafd5aff163b44f) を `build/xv6` に取得し、毎回アーカイブと [MIT ライセンス](../firmware/xv6/LICENSE)を照合して新しいディレクトリに展開します。QEMU は不要です。

[記録した環境](results/xv6-build.json)で独立に2回ビルドし、カーネル、ファイルシステム、RAM イメージのハッシュが一致しました。出力は `build/cva6/xv6/{kernel.elf,fs.img,ram.hex,build.json}` です。割り当て開始前の空き領域は107ページです。ディスクには xv6 の README と `init`、`sh`、`echo`、`cat`、`ls` を収録しました。

| 物理アドレス範囲（上限を含まず） | 用途 |
| --- | --- |
| `0x80000000–0x80080000` | hart 0 が先頭から実行。ELF の RX 領域、RW 領域、ゼロ初期化部分と PHYSTOP までの空きページ。 |
| `0x80080000–0x80100000` | 1024 バイト × 512 ブロック。[同期式ドライバ](../firmware/xv6/ramdisk.c)がカーネルの恒等写像を使います。 |

[移植差分](../firmware/xv6/cva6.patch)ではプロセス上限を8にし、PLIC は UART の割り込み番号10を有効にします。リーフ PTE に A を、書き込み可能なリーフに D を設定します。[M モードの処理](../firmware/xv6/machine.S)は M7a-6 と同じ MMIO から時刻を読み、MTIP を解除して STIP を通知します。専用ルーチンで発行する S モードの ecall で STIP を解除し、次回の期限を設定します。U モードの ecall は xv6 に委譲します。

[オフラインテスト](../tests/test_xv6.py)では BSS を含めた重複、実行開始位置の権限、ディスク容量とスーパーブロックを検査します。割り込みの繰り返し、ページ権限、アロケータ初期化前後とページング有効化後のディスク内容、シェルの対話試験は実行時に確認する項目です。
