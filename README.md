# Windows 向け LaTeX 執筆環境

Windows のローカル NTFS に論文を置き、Windows 版 VS Code と LaTeX Workshop で編集・PDF 閲覧を行います。保存すると、LaTeX Workshop が WSL2 の Docker Engine を呼び出し、取得済みの TeX Live イメージでコンパイルします。Git 操作は Git for Windows が担当します。

```text
NTFS 上の論文 → Windows 版 VS Code / LaTeX Workshop → WSL2 の Docker Engine → TeX Live
      └─ Git for Windows                                  └─ ルート文書の隣の build/
```

コンパイルには固定したイメージを使い、自動 pull とコンテナのネットワークを無効にします。日常の編集・ビルドには Dev Container、VS Code Server、Docker Desktop、専用のプロジェクト管理 CLI が不要です。

## 必要なソフトウェア

| 場所 | ソフトウェア |
|---|---|
| Windows | [VS Code](https://code.visualstudio.com/docs/setup/windows)、[LaTeX Workshop](https://marketplace.visualstudio.com/items?itemName=James-Yu.latex-workshop)、[Git for Windows](https://git-scm.com/download/win) |
| WSL2 | [WSL2 の Linux ディストリビューション](https://learn.microsoft.com/windows/wsl/install)、その中の [Docker Engine](https://docs.docker.com/engine/install/) と Python 3.9 以降、対象の TeX Live イメージ |
| Codex を使う場合 | Windows 版 ChatGPT アプリの Codex |

## 初回セットアップ

1. 接続できる間に必要なソフトウェアと LaTeX Workshop を導入します。Windows の PowerShell で `wsl --list --verbose` を実行して WSL2 の対象名を確認します。WSL 側では実際にビルドする一般ユーザーで次の確認を行います。

   ```bash
   python3 --version
   docker --host unix:///var/run/docker.sock info
   ```

2. このリポジトリを WSL からアクセスできる場所に用意し、[ビルドラッパー](bin/latex-build.py) の WSL 側絶対パスを確認します。新構成は VS Code の recipe からラッパーを直接呼び出します。
3. 接続中に使用する TeX Live イメージを明示的に取得するか、手元のアーカイブから復元します。使用するローカルタグを指定し、対応する RepoDigest を確認します。復元後に RepoDigest が解決しないときの照合方法は [オフライン運用手順](docs/offline-workflow.md#tex-live-のバックアップ) にあります。

   ```bash
   docker --host unix:///var/run/docker.sock image inspect \
       --format '{{json .RepoDigests}}' 'texlive/texlive:<取得済みタグ>'
   ```

4. Windows 版 VS Code の **Preferences: Open User Settings (JSON)** で、既定プロファイルの通常のユーザー設定に [LaTeX Workshop の設定例](templates/vscode/latex-workshop.json) の各キーを取り込みます。WSL ディストリビューション名、ラッパーの WSL 側絶対パス、取得済みイメージの固定参照を実際の値に置き換えます。個人環境固有の値はユーザー設定だけに置きます。新規プロジェクトは通常のローカルウィンドウで開くと、この設定を引き継ぎます。
5. 合成文書のフォルダーを Windows 版 VS Code のローカルウィンドウで開き、ルートの `.tex` に対して **LaTeX Workshop: Build LaTeX project** と **View LaTeX PDF** を実行します。子ファイルを保存し、ルート文書の隣の `build/` と PDF タブが更新されることを確認します。

## プロジェクトを作る・移す

新規の場合は NTFS 上にフォルダーを作り、Git for Windows の `git init` または `git clone` で始めます。[latexmkrc テンプレート](templates/latexmkrc/) からエンジンを選び、生成物は [Git 除外設定例](templates/gitignore/latex.gitignore) を参考に除外します。既存プロジェクトのエンジンは現在の `latexmkrc` または `.latexmkrc` を引き継ぎます。設定の優先順はルート文書の親、開いているプロジェクトルートで、どちらにも設定がなければ pdfLaTeX を使用します。

既存の astex／Dev Container プロジェクトは、元のフォルダーを残して `.git` と未コミットのファイルを含むコピーを作ります。Git の状態を照合し、古い VS Code 設定の競合項目だけを確認します。[移行・新規作成・切り戻し手順](docs/project-migration.md)

GitHub を正とする場合は既存の GitHub remote と upstream を使用します。Overleaf に直接接続する場合は、Overleaf の単一ブランチとローカル側の作業ブランチの対応を確認します。GitHub を正として Overleaf GitHub Sync を利用する場合は、その同期設定に従います。[リモート別の運用](docs/project-migration.md#リモート別の運用)

## オフライン執筆・バックアップ

ビルドに必要なイメージ、フォント、素材を事前にそろえます。通信が不安定な間もローカル保存とコミットを行い、再接続後に差分を確認して同期します。VS Code・拡張の更新抑止設定、WSL2 と Docker の復旧、TeX Live のアーカイブ・チェックサム・固定参照の照合を [オフライン運用手順](docs/offline-workflow.md) にまとめています。

## Windows 版 Codex

必要に応じて、[論文用 AGENTS.md](templates/AGENTS.md) を論文リポジトリのルートへ手動で配置します。Windows 版 Codex で同じフォルダーを開き、Codex は `%APPDATA%\Code\User\settings.json` とワークスペースの設定を調べ、有効な recipe と tool から同じラッパーを使います。Task 007 の試験では、Codex から WSL サービスに接続するときにサンドボックス外での実行許可が必要でした。[Windows 版 Codex の利用手順](docs/codex-windows.md)

## トラブルシューティング

| 症状 | 確認すること |
|---|---|
| 旧 recipe が実行される | VS Code がローカルウィンドウで、意図したプロファイルを使用しているか確認します。`.vscode/settings.json` やワークスペース設定が recipe を上書きしていないか確認します。 |
| Docker Engine 不達、固定イメージ欠落 | WSL のディストリビューション名、ソケットへのアクセス、取得済みイメージの参照を確認し、[復旧手順](docs/offline-workflow.md#wsl2-と-docker-の復旧) に従います。 |
| PDF が古い、更新されない | LaTeX Workshop の出力と Problems を確認します。ルート文書を手動ビルドし、今回の成功と `build/` の PDF の更新を確かめます。 |
| Codex の WSL 接続が拒否された | WSL に接続する操作と対象が試験・作業範囲内であることを確認し、必要な実行許可をユーザーが判断します。 |

## 検証状況

- **確認済み** — 4エンジンのビルド、移行した upLaTeX の Windows GUI での保存・PDF 更新・双方向 SyncTeX・エラー復旧、Git for Windows のローカルコミット、Windows 版 Codex による編集と再ビルド。[Task 004 の報告](tasks/reports/004_standalone_compile_wrapper.md) · [Task 007 の報告](tasks/reports/007_integration_test.md)
- **未検証** — Windows の完全な回線断、オフラインでの WSL2／Docker Engine のコールドスタートと実停止からの復旧、空の Docker ストアへの完全復元と復元イメージによるビルド、実 GitHub・Overleaf との同期、専用 VS Code インストールでの進行中の更新の影響。[Task 007 の報告](tasks/reports/007_integration_test.md#未検証)

旧構成のファイルの扱い、実運用への切り替え、切り戻し、マージ前の確認は [リリース準備の手順](docs/release-preparation.md) を参照してください。
