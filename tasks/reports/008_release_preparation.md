# Task 008 — Release Preparation

**Review。** README を採用構成に合わせ、新規利用者が初回セットアップから初回ビルドまで実行できるようにした。既存プロジェクトの移行、オフライン運用、Windows 版 Codex、バックアップと復旧は詳細文書へまとめた。利用者による手動 GUI と Windows 版 Codex の結果は [Task 007 報告書](007_integration_test.md) に反映し、Task 007 を Done に更新した。

## 構成と切り替え

- [README](../../README.md) は Windows NTFS、Windows 版 VS Code／LaTeX Workshop、Git for Windows、WSL2＋Docker を中心に再構成した。新構成の実行には Python 標準ライブラリと既存 Docker Engine を使う。旧 CLI の `fzf`、GitHub CLI、Dev Containers 拡張や設定処理は、新構成の依存関係から外した。
- 旧 CLI／launcher、旧インストーラー、Dev Container テンプレートと関連テストを撤去候補として整理した。従来の参照パスを維持する判断を採ったため、旧ファイルは現行の場所に保持した。旧版と切り戻し経路の確保を撤去の条件とする。初回導入、切り替え・切り戻し、マージ前の確認事項は [リリース準備の手順](../../docs/release-preparation.md) に記載した。
- Windows 版 Codex からの WSL 接続に必要だったサンドボックス外の実行許可を、[Codex 利用手順](../../docs/codex-windows.md) に反映した。

## 確認結果

| 確認 | 結果 |
|---|---|
| 文書と実装 | 変更した文書のローカルリンクと見出しへの参照、設定例の recipe と tool の対応、パスのプレースホルダー、出力先を照合した。イメージの自動 pull とコンテナのネットワークが無効になることを既存ラッパーで確認した。 |
| 公開情報 | 公開候補の作業ツリーと今回の差分を対象に、既知のローカル識別子・ホームパスと代表的な認証情報パターンを調べた。URL とメール形式の候補は、外部の公開資料、Git URL の例、合成試験用の値として確認した。検出値は転載していない。コミットへの到達可能な履歴・メタデータと実際の公開先の最終点検は、承認後のマージ・配布前チェックに残した。 |
| テスト | 単体・回帰試験21件が成功し、`git diff --check` を通過した。既存の GUI、性能、全エンジンの試験は Task 003〜007 の結果を使用した。 |

完全な回線断、WSL2／Docker Engine のオフライン起動と実停止からの復旧、空の Docker ストアへの完全復元、実際の GitHub・Overleaf との同期、専用インストールで進行中の VS Code 更新の再現は未検証。リリース説明と受入判定では [Task 007 の未検証一覧](007_integration_test.md#未検証) を引き継ぐ。今回の変更範囲は開発 worktree の文書。main へのマージ、配布、実運用への切り替えは承認が必要な別作業。
