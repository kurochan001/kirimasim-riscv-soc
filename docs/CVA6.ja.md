# CVA6 の実行手順と記録

[English](CVA6.md) · [開発計画](PLAN.ja.md#cva6) · [構成図](ARCHITECTURE.ja.md#cva6)

## M7a-1　初回フェッチ

macOS または Linux で Git、Python 3.12、[kirimasim](https://github.com/kurochan001/kirimasim#building) を用意します。必要に応じて実行ファイルのパスを `KIRIMASIM` に指定します。`make m7a-1` または `python3 tools/cva6.py all` を実行します。初回フェッチの試験にはファームウェアとクロスコンパイラは不要です。

| Python の工程 | `build/cva6/` 以下での処理 |
| --- | --- |
| `fetch` | [固定したファイル](../rtl/cva6/sources.toml)を `source/` に取得し、SHA-256 を検査 |
| `build` | 入力を `design/` にコピーし、下記の変更を適用。`rtl.f` と `build.json` を作成 |
| `run` | 準備したファイルを検査し、kirimasim を実行。`fetch/events.log`、`stderr.log`、`run.json` を保存。ホストの制限時間は既定で 180 秒 |
| `check` | ハッシュと AXI 読み出しを検査し、`fetch/result.json` を作成 |

[テストベンチ](../sim/cva6/fetch_tb.sv)は[上流の RV64 Linux 用構成](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv)で hart 0 を起動します。シミュレーション用に `FpgaEn=0` を指定します。M/S/U、Sv39、PMP 8 エントリ、命令キャッシュ 16 KiB、データキャッシュ 32 KiB の構成です。SRAM は動作モデルを使い、リセットを 8 クロック保持します。AXI 読み出しアドレスを受理すると、データを返す前に停止します。4,096 クロック以内に `0x80000000` を先頭とする 8 バイト × 2 ビートの要求が来ることを検査します。先行する書き込みは失敗です。

[2027-01-01 の実測](results/cva6-m7a-1.json)では、kirimasim 0.7.5、VM、4 値、seed 0 でリセット解除後 260 サイクル目にアドレスを受理しました。`ARLEN=1`、`ARSIZE=3` でした。ここでは RTL 展開と初回要求を確認しました。命令確定、RAM アクセス、OS 起動は別試験です。定数比較、成立しないシーケンス、表示書式の警告は診断ログに残ります。

## 取得元と変更点

- [CVA6 の一覧](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/Flist.cva6)と [HPDcache の一覧](https://github.com/openhwgroup/cv-hpdcache/blob/84793b6b6729e889f042b9f96d8a3df907843029/rtl/hpdcache.Flist)から RTL 241 ファイルを使用します。ヘッダー 13 個、[CVFPU](https://github.com/openhwgroup/cvfpu/tree/355c388ed0899643d41194aed22d3bd2c09e84b3) とその[除算器](https://github.com/pulp-platform/fpu_div_sqrt_mvp/tree/86e1f558b3c95e91577c41b2fc452c86b04e85ac)、下記パッチも固定しています。上流のファイルは Solderpad および Apache の表示を保持したまま別途取得します。
- [CVA6 指定の HPDcache パッチ](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/verif/patches/hpdcache-bufferable-attribute.patch)のうち RTL 用の変更を適用し、bufferable 属性を追加します。単体テストベンチ向けの変更は除きます。
- `utils_macros.svh` の `$fatal` に、診断文字列より前の引数として数値 1 を追加します（IEEE 1800-2023 §20.10）。アサーション失敗時に実行を停止する動作は維持します。
