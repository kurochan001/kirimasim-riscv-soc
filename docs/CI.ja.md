# CI と手元での検査

[ドキュメント一覧](README.ja.md) · [English](CI.md) · [AI 開発方針](../AI_POLICY.ja.md)

README の **CI** はリポジトリの検査結果、**AI 方針の検査** は方針文書とコミット末尾の記録の検査結果です。どちらも `main` の状態を示します。CPU の RTL と OS のイメージはまだ使いません。

## 最初の実行

Git と Python 3.12 を用意してください。クローン後の検査はオフラインで動作します。Python の追加パッケージ、RISC-V コンパイラ、kirimasim は不要です。

```sh
git clone https://github.com/kurochan001/kirimasim-riscv-soc.git
cd kirimasim-riscv-soc
python3 tools/local_ci.py
```

[ローカル CI](../tools/local_ci.py) は方針文書を検査してから単体テストを実行します。すべて成功すれば最後に `OK` と表示し、終了コード 0 を返します。作業ツリーの文書と、実際にコミットした内容を区別するため、直近の 1 コミットの記録も検査するときは次を使います。

```sh
python3 tools/local_ci.py "$(git rev-parse HEAD^)" "$(git rev-parse HEAD)"
```

2 引数は比較元と対象の完全なコミット SHA です。比較元を除き、対象に含まれる新規コミットを検査します。引数を省くと実際の履歴は検査しません。

## GitHub Actions

| ワークフロー | 起動条件 | 実行環境と内容 |
| --- | --- | --- |
| [CI](../.github/workflows/ci.yml) | `main` への push、プルリクエスト、手動実行 | Ubuntu 24.04 と macOS 26 で Python 3.12 を使用し、手元と同じコマンドを実行します。 |
| [AI policy](../.github/workflows/ai-policy.yml) | `main` への push、プルリクエスト | Ubuntu 24.04 で履歴を取得し、方針文書と対象コミットのトレーラーを検査します。 |

両方ともリポジトリは読み取り専用です。CI は Markdown だけの変更も対象にします。外部サイトの稼働やバッジ画像の配信は合否に含めません。

## 検査で失敗したとき

| 症状 | 確認方法 |
| --- | --- |
| 日英の文書またはリンクのエラー | [文書テスト](../tests/test_repository.py)に表示されるファイル、行、リンク先を確認します。本文中の相対リンクと見出しを検査します。外部 URL や Mermaid の描画結果は別途確認してください。 |
| Ibex の計算例が不一致 | [メモリマップ](PLAN.ja.md#ibex)と[計算例](ARCHITECTURE.ja.md#ibex)を照合します。RAM 容量、レジスタ領域の重なりと境界、最初の命令のワード番号、タイマベクタ、バイト書き込み結果を確認します。 |
| ライセンスが不一致 | 改行を含む [LICENSE](../LICENSE) の差分を調べます。意図しない変更なら原文に戻します。 |
| AI 方針のエラー | [方針](../AI_POLICY.ja.md)へのリンク、版、商用 EDA ツールの規定、コミットの最後の空行と `Assisted-by` の書式を確認します。 |
| CI の実行が始まらない | Actions で対象のブランチ、コミット SHA、起動条件、ランナーの割り当てを確認します。実行前の停止はテスト失敗と分けて記録します。ランナーが割り当てられずに取り消されたジョブは、`gh run rerun <run ID> --failed` で再実行できます。 |

個別に再実行するには次の 2 コマンドを使います。

```sh
python3 .github/scripts/check_ai_policy.py
python3 -B -m unittest discover -s tests -v
```

[方針検査](../.github/scripts/check_ai_policy.py)の終了コードは成功が 0、指摘ありが 10、検査を完了できなかった場合が 50 です。人だけで作成した変更もあるため、`Assisted-by` の有無だけでは違反を判定しません。申告漏れ、証拠の出所、人のレビューの有無は人が確認します。

## 共通ファイルと今後の拡張

AI 方針のスクリプトとワークフローは [kirimasim-bench](https://github.com/kurochan001/kirimasim-bench/tree/b7fa802500d20eff0cac44a2159b1ba0537c25d2/.github)、ライセンスの原文と参照文書は [kirima-lint](https://github.com/kurochan001/kirima-lint/tree/f6cbebcee424ef0e24913c2c3366d2e127efec9c) と同じものです。[方針検査の単体テスト](../tests/test_policy.py)は一時的な Git リポジトリを使い、対象範囲の外にあるコミットや、不正な申告を含む途中のコミットを区別できるか確認します。

[Ibex の単体テスト](../tests/test_ibex.py)は合成した入力でイメージ生成と判定を検査します。実際の RTL の回帰試験は [Ibex の実行手順](IBEX.ja.md)に沿って別途実行します。xv6 と Linux の起動は実時間とメモリ消費を測定してから、長時間の検証枠に分けます。
