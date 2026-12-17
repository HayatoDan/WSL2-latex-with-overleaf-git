# Task 008 — Release Preparation

## 目的

採用した Windows NTFS、Windows 版 VS Code と LaTeX Workshop、Git for Windows、WSL2＋Docker の構成を、初回セットアップから日常運用・移行・復旧までたどれる状態にする。Windows 版 ChatGPT アプリの Codex による執筆も対象に含める。

## 作業と完了条件

- README を採用構成に合わせて刷新し、移行、Codex、オフライン・イメージ復旧の詳細は既存文書へ案内する。
- 旧 CLI、launcher、インストーラー、Dev Container 設定とテストの依存関係を確認し、削除候補、理由、保持条件を整理する。現行運用や切り戻しに必要なファイルは保持する。
- 公開対象の作業ツリーと今回の差分を確認する。設定例、現在のラッパー、テスト、文書に矛盾がないか確認し、検証済みと未検証の範囲を明記する。
- 実運用の移行と切り戻し、および main へのマージ前の確認項目を文書化する。結果を報告して Review に更新する。

実運用への適用、main へのマージ、配布・リリースは別作業とする。
