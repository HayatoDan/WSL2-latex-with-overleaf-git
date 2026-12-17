# astex プロジェクトを Windows NTFS に移す

Windows 版 VS Code のローカルウィンドウでプロジェクトを開き、Git for Windows で管理する。LaTeX Workshop のユーザー設定から WSL2 上のビルドラッパーを呼び出す。移行は、Linux 上の移行元を維持したまま別の NTFS フォルダーに複製し、複製側を検証してから切り替える。

## 1. 移行前の確認

- 移行元で編集中のファイルを保存し、エディタ、コンテナのビルド、Git 操作、同期を止める。同期は確認が終わるまで手動とする。移行元とバックアップは書き換えずに保管する。
- 移行元の `.git` が実ディレクトリであり、`git rev-parse --show-toplevel` がこのフォルダーを示すことを確認する。リンクされた worktree、サブモジュール、外部 Git オブジェクト (`.git/objects/info/alternates`)、外部 LFS ストレージ、シンボリックリンク、マウントポイント、途中の merge/rebase がある場合は、それぞれの依存先や状態を解決してから移す。パス付きの `core.worktree`、フック、include、フィルター、署名設定も移行先で参照可能か確認する。参照先が移行元を指す場合は、そのまま移行先で Git を実行しない。[git-worktree](https://git-scm.com/docs/git-worktree) · [git-config](https://git-scm.com/docs/git-config)
- `git status --porcelain=v1 -uall`、`git branch -avv`、`git show-ref`、`git diff`、`git diff --cached`、`git remote -v` を移行元で確認する。未コミット、未追跡、無視ファイルのうち必要な原稿や資料を把握する。Git の出力に私的な URL 等がある場合は手元だけで扱う。
- ファイル、ディレクトリ、ブランチ、タグに大文字小文字だけが異なる名前がないか調べる。Windows の予約名（`CON`、`NUL`、`COM1` など）、禁止文字、末尾の空白・ピリオド、長すぎるパスも確認する。該当する場合は、保管した移行元と別の Linux 側の作業コピーで改名・参照修正してから再確認する。大小文字だけの改名は中間名を経由する。日本語・空白は通常のパスとして個別に引用する。[Windows の命名規則](https://learn.microsoft.com/windows/win32/fileio/naming-a-file) · [WSL の大文字小文字の扱い](https://learn.microsoft.com/windows/wsl/case-sensitivity)

## 2. NTFS にコピーして照合する

WSL から、まだ存在しない移行先にフォルダー全体をコピーする。これにより `.git`、インデックス、作業ファイル、未追跡ファイル、無視ファイルを同じ時点から引き継げる。移行元は残す。

```bash
source_folder='<WSL 側の移行元>'
target_folder='<WSL から見た NTFS 上の新しいフォルダー>'
test ! -e "$target_folder" && test ! -L "$target_folder" &&
    cp -R --preserve=timestamps -- "$source_folder" "$target_folder"
```

コピーに失敗したら、その途中のコピーを保管して終了し、原因を解消した上で別の空の移行先を選ぶ。ファイル内容はブラウザーやエディタで保存し直す前に照合する。

移行先を Windows PowerShell から開き、Git for Windows で次を確認する。通常の大文字小文字を区別しない NTFS で、Linux からコピーしたリポジトリのローカル設定が異なる場合は、移行先だけで `git config --local core.ignoreCase true` と `git config --local core.filemode false` を設定する。未ステージの実行ビット変更が必要なプロジェクトでは、移行前にその意図を記録して個別に取り込む。

```powershell
git fsck --full
git show-ref
git branch -avv
git status --porcelain=v1 -uall
git diff
git diff --cached
git remote -v
```

コミット ID、ローカル／追跡ブランチ、タグ、現在のブランチ、リモート、ステージ済み・未ステージの差分、未追跡資料を移行元と比較する。リモートが WSL 固有のパスを参照する場合は、照合後、移行先だけを Windows で利用できる接続先に直す。改行はまず現行の `.gitattributes` と `git ls-files --eol` を確認し、コピーした内容を維持する。共同編集方針として LF に統一する場合は、`*.tex text eol=lf` 等を合意した上で別変更として扱う。移行確認と一括正規化を同時に行うと、既存の編集差分を見分けにくくなる。[gitattributes](https://git-scm.com/docs/gitattributes)

## 3. Windows で開いて構成を確認する

- Windows 版 VS Code で移行先を **Open Folder** し、ローカルウィンドウのまま開く。既存の `.devcontainer/` は切り戻しや利用者のため保持し、Dev Container を開く操作はこの確認では使わない。廃止は共同編集者と合意した上で別変更として扱う。
- `.vscode/settings.json` や普段開く `.code-workspace` を点検する。古い LaTeX Workshop の recipe、tool、Docker、出力先の上書きがあれば、移行コピーで競合する項目だけを取り除くか、共有可能な設定に調整する。フォーマット、辞書など他の設定は保持する。Windows 側に固有の実行値は有効な VS Code プロファイルのユーザー設定に置く。[VS Code の設定スコープ](https://code.visualstudio.com/docs/configure/settings)
- 既存の `latexmkrc` はエンジンの設定元として維持する。ルート文書の隣、次にプロジェクトルートの rc が使われる。コンテナ固有の旧マウント、WSL 固有の絶対パス、プロジェクト外への依存があれば、複製側で確認する。
- `build/` を `.gitignore` に追加すると、ルート文書がサブディレクトリにあっても生成先を除外できる。`git check-ignore -v -- <build ファイル>` と `git ls-files -- ':(glob)**/build/**'` で確認する。追跡済みの生成物は ignore だけでは外れないため、確認済みのファイルだけを別変更でインデックスから外す。共有用 PDF や入力資料の除外は個別に判断する。
- [ユーザー設定例](../templates/vscode/latex-workshop.json)を適用し、ルート文書と子を開いてビルド、保存、PDF タブの表示と更新を確認する。移行先の Git 状態が予想どおりであることを確認してから切り替える。

## リモート別の運用

| リモート | 切り替え後の運用 |
|---|---|
| Overleaf 直接 | コピーしたリモートを正とし、リモートが公開する単一ブランチを確認する。通常は `master` が使われる。ローカルの作業ブランチは保持し、同期時だけ合意したローカルブランチと Overleaf の対象を対応させる。利用資格とトークン認証は Overleaf の手順で確認し、URL やファイルにトークンを書かない。[Overleaf Git 連携](https://docs.overleaf.com/integrations-and-add-ons/git-integration-and-github-synchronization/git-integration) · [ブランチと制約](https://docs.overleaf.com/integrations-and-add-ons/git-integration-and-github-synchronization/git-integration/advanced-git-operations) |
| GitHub | 既存の origin と作業ブランチの upstream を維持する。接続後に fetch して差分を確認し、既存の認証方式・保護ブランチ・PR 運用に従う。GitHub を正として Overleaf の GitHub Sync を使う場合は、その設定済み連携で同期する。[GitHub のリモート](https://docs.github.com/en/get-started/git-basics/about-remote-repositories) |

## 新規プロジェクト

既存リモートがある場合は Git for Windows で NTFS 上に clone する。新規ローカルプロジェクトは NTFS にフォルダーを作成し、Git for Windows で `git init` する。原稿、必要な [latexmkrc テンプレート](../templates/latexmkrc/)、`build/` を含む Git 除外設定を用意し、Windows 版 VS Code で開いて同じユーザー設定でビルドする。Codex を使う場合は [論文用 AGENTS.md](../templates/AGENTS.md) をプロジェクトのルートに配置する。既に同名のファイルがある場合は必要な方針だけを統合する。

## ロールバック

移行先の VS Code を閉じ、同期を止める。移行後に編集やコミットがあれば、作業ツリーと `.git` を含む移行先を別名で保管する。切り替え前の Linux 側プロジェクトを従来の方法で開き、移行前の Git 状態とローカル原稿を確認する。移行先にしかない編集は差分を確認して選択的に取り込む。すでにリモートへの同期が行われた場合は、移行先を保管したままリモートとの差分を確認し、共同編集のルールに従って調整する。
