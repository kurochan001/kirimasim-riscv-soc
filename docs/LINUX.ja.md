# RV64 Linux のシェル

[English](LINUX.md) · [合格条件](PLAN.ja.md#linux) · [QEMU の記録](results/linux-qemu.json)

## Mac でのソフトウェア試験

QEMU の `virt` で Linux 6.18.71 が起動し、静的リンクした BusyBox 1.37 のシェルでコマンドを実行できました。2 回のビルドで読み込む 4 領域のハッシュが一致し、異なる番号で応答を確認しました。M8～M10 の合格には別途 kirimasim での確認が必要です。

Python 3.12 以降、GNU Make、RISC-V 用のベアメタル GCC と objcopy、LLVM、LLD、dtc、`qemu-system-riscv64` を使います。Apple Silicon では Homebrew の `llvm` と `lld` も検索します。必要に応じて `PYTHON` と `RISCV_CC` を指定してください。

```sh
make qemu-sbi
make qemu-linux
make linux-console
```

1 行目で S モードのタイマー試験を行います。2 行目でカーネルの起動表示、PID 1 の確認、2 つのコマンド、各結果行と次のプロンプトを検査します。3 行目は対話用です。`#` が表示されたら `uname -m` を試せます。終了は Ctrl-A に続けて X です。ネットワークもホストのディスクも接続しません。ビルド済みなら `python3 tools/linux_qemu.py --interactive --reuse` で起動できます。

## メモリ配置

| 物理アドレス | 内容 |
| --- | --- |
| `0x80000000` | RAM 128 MiB の先頭に OpenSBI v1.10 Generic FW_PAYLOAD |
| `0x80200000` | S モードの試験プログラムまたは 2 MiB 境界の Linux Image |
| `0x82100000` | a0 に hart ID、a1 に DTB の物理アドレスを入れるリセットコード |
| `0x82200000` | RV64 単一 hart、Sv39、10 MHz、CLINT、PLIC、UART の DTB |
| `0x84000000` | Linux 起動時のみ外部 newc initramfs |

起動レジスタと配置は [RISC-V の起動規約](https://docs.kernel.org/arch/riscv/boot.html)に従います。公開カーネルのバイナリをそのまま使えるよう、[initramfs](https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html) はデバイスツリー経由で渡します。計画にあるカーネル組み込み方式は未検証です。自作の `/init` が PID 1、Linux、riscv64、単調時計の進行を確認してから `LINUX_PID1_OK` を出力し、`/bin/sh -i` を実行します。

初回は版を固定した OpenSBI と Alpine v3.23 riscv64 の linux-lts、busybox-static のバイナリパッケージを取得し、使用時に毎回ハッシュを検査します。取得物や生成バイナリは Git 管理外の `build/linux/` に置きます。取得元、ビルド指定、ツールの版とハッシュは `build.json`、`boot.json`、`qemu.json` に、端末の出力は `qemu.log` に残ります。タイマー試験は `sbi-test/` に分けています。配布元の更新で旧版が消えた場合は、保存しておいた同じパッケージを使います。
