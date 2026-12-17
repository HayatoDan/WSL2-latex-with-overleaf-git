# Task 006 — Project Migration

## 目的

既存の astex／Dev Container プロジェクトを、Windows NTFS、Git for Windows、Windows 版 VS Code と LaTeX Workshop、WSL2＋Docker の構成へ安全に移せる手順を作る。

## 作業と完了条件

- 独立した通常の Git 作業ツリーを複製し、履歴、ブランチ、リモート、インデックス、作業ファイルを比較する。移行先で既存の `latexmkrc` を使ってビルドし、移行元を保持した切り戻しを試す。
- GitHub と Overleaf を直接リモートとする場合の手順、Dev Container と VS Code 設定の整理、Windows ファイル名と改行、生成物、新規プロジェクトの手順を記録する。
- 論文リポジトリ向けの `templates/AGENTS.md` と Windows 版 Codex の利用手順を作る。LaTeX Workshop の有効な設定から recipe と tool を特定し、同じラッパーを使う。実際の Windows 版 Codex アプリでの操作は Task 007 に引き継ぐ。
- 実運用、共有設定、本物のリモートへの書き込みと認証変更は対象外。移行ツールを追加せず、検証結果と未検証事項を報告して Review とする。
