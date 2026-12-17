# Development Tasks

## Objective

Standalone Docker-based LaTeX environment
with offline support.

既存の論文執筆環境を維持しながら，
Dev Container に依存しない LaTeX 環境を開発する．

## Development environment

- Branch: feature/standalone-docker
- Worktree: astex-next
- Production environment: existing astex environment

## Status

| ID  | Task                   | Status  | Dependency |
|-----|------------------------|---------|------------|
| 000 | Environment Isolation  | Done    | -          |
| 000a | Public Report Sanitization | Done | 000 |
| 001 | Architecture Design    | Done    | 000        |
| 002 | Docker Backend PoC     | Done    | 001        |
| 003 | VS Code Integration and Minimal Architecture Selection | Done | 002        |
| 004 | Standalone Compile Wrapper | Done | 003        |
| 005 | Offline Workflow       | Done | 004        |
| 006 | Project Migration      | Done | 004, 005   |
| 007 | Integration Test       | Done | 003-006    |
| 008 | Release Preparation    | Done | 007        |
| 009 | Production Migration   | Done | 008        |

## Status definitions

- Planned: 未着手・詳細未確定
- Ready: 実行可能
- In Progress: 作業中
- Blocked: 問題により停止
- Review: ユーザーによる確認待ち
- Done: 完了

## Task files

tasks/NNN_task_name.md

## Reports

tasks/reports/NNN_task_name.md

## Workflow

1. ユーザーがタスクを指定する．
2. Codex が AGENTS.md とタスク指示書を確認する．
3. Codex が指定されたタスクを実行する．
4. Codex が作業報告書を作成する．
5. Codex が本ファイルの進捗を更新する．
6. ユーザーが成果物を確認する．
7. 必要に応じて修正する．
8. 次のタスクに進む．

## Notes

- Task 003 で Windows NTFS，Git for Windows，Windows 版 VS Code と LaTeX Workshop，WSL2＋Docker によるコンパイルを正式採用した．
- Task 008 までは既存の論文執筆環境を変更しない．
- Task 009 はユーザーによる明示的な承認を必須とする．
- Task 005・006 の未検証事項は [Task 007 の引継ぎ](007_integration_test.md) を参照．
- 開発と先行論文1件の正式移行は完了した。残りの論文への展開、未検証項目、旧環境の廃止は今後の運用課題として管理する。[Task 009 報告](reports/009_production_migration.md#開発完了と今後の運用課題)
