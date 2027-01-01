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

## 最初の UART 出力

[CVA6 の手順](CVA6.ja.md)に従って `KIRIMASIM` を設定し、`make m7b-banner` と `python3 tools/xv6_run.py --seed 73` を実行します。[VM での2回の試験](results/xv6-banner.json)には M7a の例外入口の回避策を使いました。実行した命令はどちらも3,830件で、命令とイベントの記録がそれぞれ一致しました。hart 0 は `0x80000000` で起動し、MMIO で読んだ時刻の1,000,000ティック後に最初の期限を設定しました。MRET で S モードの `0x80000e60` に移り、UART の分周値を3に設定しました。[テストベンチ](../sim/cva6/xv6_tb.sv)が `\nxv6 kernel is booting\n\n` の全24バイトの最終応答を確認したのは6,443サイクル目です。この試験は `kinit()` の直前で終了します。UART の初期化とポーリング送信を確認しました。UART 割り込みとシェル入力は未確認です。

## ディスク内容の検査

`make m7b-disk` は計測用カーネルを別に実行します。上限は実時間で7,200秒、シミュレーションで300万サイクルです。[計測用差分](../firmware/xv6/disk_probe.patch)は実際の `kinit()` の前後で検査専用レジスタ `0x10000010` に順序を保証して書き込みます。ページ全体の初期化には[整列した64ビット書き込み](../firmware/xv6/disk_probe.S)を使い、解放時と割り当て時も元の値で埋めます。テストベンチが各時点の RAM 上半分を保存します。カーネルはページテーブルを作成してページングを有効化し、`satp` を読み、ディスク全体を64ビットずつレジスタ t0 に読み出します。プロセスの起動とディスクへの書き込みの前に終了します。

進捗は `build/cva6/xv6-disk/events.log` の snapshot 行で確認できます。`run.json` ができたら `make m7b-disk-check` で[ホスト側の検査](../tools/xv6_disk_check.py)を再実行できます。カーネルの関数呼び出し順、Sv39 の有効なルート、S モードでの連続アドレスの読み出し、3か所の SHA-256 一致、予約領域への AXI 書き込みがないこと、終了コード 0 を検査します。初期化前の一致だけでは合格になりません。
