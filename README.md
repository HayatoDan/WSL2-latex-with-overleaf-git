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

以下は **Windows と Ubuntu（WSL2）** での手順です。接続できる間に、上から順に進めます。コマンドの前に記載した **PowerShell** と **Ubuntu（WSL）** は、入力する画面の名前です。既に動いている環境では導入済みの項目を飛ばしてください。

### 1. Windows に VS Code、LaTeX Workshop、Git を入れる

1. [Windows 版 VS Code](https://code.visualstudio.com/docs/setup/windows) と [Git for Windows](https://git-scm.com/download/win) の各インストーラーを実行します。
2. Windows のスタートメニューから **Visual Studio Code** を起動します。左の拡張機能アイコンを押し、`James-Yu.latex-workshop` を検索して **LaTeX Workshop** の **インストール** を押します。
3. VS Code のインストール後に開き直した **PowerShell** で、次の2つのコマンドがバージョンを表示することを確かめます。

```powershell
code --version
git --version
```

### 2. Ubuntu が WSL2 で動くことを確認する

**PowerShell** で以下を実行し、使うディストリビューションの `NAME` と `VERSION` を確認します。Ubuntu の名前は環境によって `Ubuntu`、`Ubuntu-24.04` などになります。

```powershell
wsl --list --verbose
```

Ubuntu が未導入の場合は、**管理者として開いた PowerShell** で次を実行します。再起動を求められたら再起動し、スタートメニューから **Ubuntu** を開いて、初回画面で Linux のユーザー名とパスワードを作成します。既存のディストリビューションが `VERSION 1` の場合は、対象を確認してから公式手順に沿って WSL2 に切り替えます。[WSL のインストールとバージョン確認](https://learn.microsoft.com/windows/wsl/install)

```powershell
wsl --install -d Ubuntu
```

通常の **PowerShell** に戻り、次の `Ubuntu` を一覧の実際の `NAME` に置き換えて起動します。これ以降、Linux のプロンプトが表示された画面を **Ubuntu（WSL）** と呼びます。

```powershell
wsl --distribution Ubuntu
```

### 3. Ubuntu で Docker と Python を確認する

**Ubuntu（WSL）** で次を実行します。Python が3.9以降で、Docker の情報に `Server` が表示されれば手順4へ進みます。

```bash
git --version
python3 --version
docker --host unix:///var/run/docker.sock info
```

Git または Python が未導入なら、**Ubuntu（WSL）** で次を実行します。Python のバージョンは導入後にもう一度確認します。

```bash
sudo apt update
sudo apt install -y git python3
```

Docker が未導入の **新しい Ubuntu（WSL）** では、次の順に Docker の APT リポジトリを登録してインストールします。既に Docker が入っている Ubuntu では、このインストールを飛ばします。[Docker Engine の Ubuntu 向け公式手順](https://docs.docker.com/engine/install/ubuntu/#install-using-the-apt-repository)

```bash
sudo apt update
sudo apt install -y curl ca-certificates
sudo install -d -m 0755 /etc/apt/keyrings
sudo curl -fsSL -o /etc/apt/keyrings/docker.asc https://download.docker.com/linux/ubuntu/gpg
sudo chmod a+r /etc/apt/keyrings/docker.asc

docker_suite=$(. /etc/os-release && printf '%s' "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
docker_arch=$(dpkg --print-architecture)
printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu %s stable\n' \
    "$docker_arch" "$docker_suite" | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io
```

Docker Engine が停止している場合は、systemd で管理している Ubuntu で次のコマンドを実行します。[Docker サービスの起動方法](https://docs.docker.com/engine/daemon/start/)

```bash
sudo systemctl start docker
```

Docker の確認だけがソケットの権限エラーになる場合は、管理権限のある個人用の Ubuntu で次を実行します。Ubuntu の別ターミナルを開いた時も同じ設定が効くよう、グループ変更後にいったん Ubuntu を終了して入り直します。Docker グループには管理者相当の権限があります。共有環境では管理者に確認してください。[Docker を一般ユーザーで実行する公式手順](https://docs.docker.com/engine/install/linux-postinstall/#manage-docker-as-a-non-root-user)

```bash
sudo usermod -aG docker "$USER"
newgrp docker
docker --host unix:///var/run/docker.sock info
```

### 4. ラッパーと TeX Live を用意する

**Ubuntu（WSL）** で以下を実行します。GitHub の公開版を Linux 側の専用フォルダーに取得します。既にこの場所にリポジトリがある場合は、その内容と版を確認して使います。

```bash
mkdir -p "$HOME/.local/share"
git clone --branch main https://github.com/HayatoDan/WSL2-latex-with-overleaf-git.git "$HOME/.local/share/astex-source"
```

TeX Live を初めて入れる場合に限り、接続した状態で次を実行します。既存論文で固定済みのイメージがある場合は、そのイメージを引き継ぎます。

```bash
docker --host unix:///var/run/docker.sock pull texlive/texlive:latest
```

次のコマンドで取得済みイメージの固定参照を表示します。次の手順では、表示された `texlive/texlive@sha256:...` の行全体を使います。タグ `latest` は初回取得時に使い、各ビルドは固定参照で実行します。アーカイブから復元する場合は、[バックアップと復元](docs/offline-workflow.md#tex-live-のバックアップ) の照合手順を使います。

```bash
docker --host unix:///var/run/docker.sock image inspect \
    --format '{{range .RepoDigests}}{{println .}}{{end}}' texlive/texlive:latest
```

### 5. Windows 版 VS Code のユーザー設定を登録する

**Ubuntu（WSL）の対話端末**で次のブロックをまとめて貼り付けます。入力を求められたら、直前に表示した固定参照の行をそのまま貼って Enter を押します。ディストリビューション名とラッパーのパスが入力済みの JSON が表示されます。Ubuntu を開き直していてもこのブロックを実行できます。

```bash
python3 - <<'PY'
from pathlib import Path
import json
import os
import re
import subprocess

repo = Path.home() / ".local/share/astex-source"
with open("/dev/tty", encoding="utf-8") as terminal:
    print("TeX Live の固定参照を貼り付けて Enter: ", end="", flush=True)
    image = terminal.readline().strip()
if not re.fullmatch(r"(?:[a-z0-9][a-z0-9._/:-]*@)?sha256:[a-f0-9]{64}", image):
    raise SystemExit("RepoDigest または照合済みの完全なイメージ ID を入力してください。")
subprocess.run(["docker", "--host", "unix:///var/run/docker.sock",
                "image", "inspect", image], stdout=subprocess.DEVNULL, check=True)
settings = json.loads((repo / "templates/vscode/latex-workshop.json").read_text())
args = settings["latex-workshop.latex.tools"][0]["args"]
args[1] = os.environ["WSL_DISTRO_NAME"]
args[4] = str((repo / "bin/latex-build.py").resolve(strict=True))
args[5] = image
print(json.dumps(settings, ensure_ascii=False, indent=4))
PY
```

1. **Windows 版 VS Code** の既定プロファイルで `Ctrl+Shift+P` を押し、**Preferences: Open User Settings (JSON)** を選びます。
2. ファイルが空のオブジェクト `{}` なら、表示された JSON 全体を貼り付けます。既存の設定がある場合は、そのファイルを別名でバックアップしてから、外側の波括弧の内側に設定を足します。項目同士の間にはカンマを入れ、同名キーは2つ作らず値を照合して更新します。既存の recipe と tool を引き続き使う場合は、各配列へ項目を追加し、`latex-workshop.latex.recipe.default` を `"latexmk (WSL Docker)"` にします。
3. `Ctrl+S` で保存します。この設定が、新しく開く LaTeX フォルダーのビルドにも使われます。[VS Code のユーザー設定](https://code.visualstudio.com/docs/configure/settings)

次の「新規プロジェクトを作る」で最初の PDF を確認します。

## プロジェクトを作る・移す

### 新規プロジェクトを作る

**Windows の PowerShell** で次を実行します。`hello-latex` は試験用の新しいフォルダー名です。既に存在する場合は別の名前を使います。

```powershell
$project = Join-Path $env:USERPROFILE 'LaTeX\hello-latex'
if (Test-Path -LiteralPath $project) { throw "別のプロジェクト名を指定してください。" }
New-Item -ItemType Directory -Path $project | Out-Null
Set-Location -LiteralPath $project
git init
'build/' | Set-Content -Encoding ascii .gitignore
@'
\documentclass{article}
\begin{document}
Hello, LaTeX!
\end{document}
'@ | Set-Content -Encoding ascii main.tex
code --new-window .
```

1. 開いた **Windows 版 VS Code** の探索ビューから `main.tex` を開きます。`Ctrl+Shift+P` → **LaTeX Workshop: Build LaTeX project** を実行します。
2. ビルドの完了後、`Ctrl+Shift+P` → **LaTeX Workshop: View LaTeX PDF** を実行します。タブに `Hello, LaTeX!` が表示され、フォルダーに `build/main.pdf` ができれば成功です。
3. `main.tex` の文を `Hello again!` に変えて `Ctrl+S` を押します。保存後、ビルドが終わると PDF の文も変わります。PDF が更新されない場合は **出力** パネルの **LaTeX Workshop** を確認します。

この例は `latexmkrc` の既定動作で pdfLaTeX を使います。別のエンジンを使うときは、[latexmkrc テンプレート](templates/latexmkrc/) から選び、ファイル名を `latexmkrc` としてプロジェクトに置きます。

### GitHub・Overleaf にあるプロジェクトを開く

新しい作業コピーが必要なら、サービスのプロジェクト画面から Git の URL をコピーします。**Windows の PowerShell** で次を実行し、聞かれたら URL を貼ります。既存環境の未コミット変更やローカルブランチも引き継ぐ場合は、次の「既存プロジェクトを移す」を使います。

```powershell
$base = Join-Path $env:USERPROFILE 'LaTeX'
New-Item -ItemType Directory -Force -Path $base | Out-Null
$project = Join-Path $base 'my-paper'
if (Test-Path -LiteralPath $project) { throw "別のプロジェクト名を指定してください。" }
$url = Read-Host 'Git の URL'
git clone -- $url $project
if ($LASTEXITCODE -ne 0) { throw "clone に失敗しました。" }
code --new-window $project
```

VS Code でルートの `.tex` を開き、上記と同じ **Build LaTeX project** と **View LaTeX PDF** で確認します。Overleaf の認証やブランチの扱いは [リモート別の運用](docs/project-migration.md#リモート別の運用) を参照します。

### 既存の astex／Dev Container プロジェクトを移す

1. 移行元の原稿を保存し、編集・ビルド・同期を止めます。**移行元がある Ubuntu（WSL）** で次を実行し、プロジェクトの絶対パスを入力します。表示されたブランチ、変更、リモートを控えます。`.git` が実ディレクトリである通常のリポジトリ向けです。worktree、サブモジュール、シンボリックリンク、Windows で衝突する名前などがある場合は、まず [移行前の確認](docs/project-migration.md#1-移行前の確認) を行います。

   ```bash
   read -r -p '移行元の絶対パス: ' source_folder
   cd -- "$source_folder" && git rev-parse --show-toplevel &&
       git status --short --branch --untracked-files=all && git remote -v
   ```

2. **Windows の PowerShell** で移行先の親フォルダーを作り、移行する同じディストリビューションから見た Linux パスを表示します。`Ubuntu` を実際の名前に置き換えます。

   ```powershell
   $base = Join-Path $env:USERPROFILE 'LaTeX'
   New-Item -ItemType Directory -Force -Path $base | Out-Null
   wsl --distribution Ubuntu --exec wslpath -u "$($base -replace '\\','/')"
   ```

3. **手順1と同じ Ubuntu（WSL）** に戻ります。次のブロックを実行し、PowerShell に表示された親フォルダーのパスと、未作成の移行先名（例 `my-paper`）を入力します。フォルダー全体をコピーするため、`.git`、未コミット変更、未追跡ファイルも引き継ぎます。

   ```bash
   read -r -p '移行先の親の Linux パス: ' target_base
   read -r -p '移行先の新しいフォルダー名: ' project_name
   target_folder="$target_base/$project_name"
   if [[ -n "$project_name" && "$project_name" != */* && "$project_name" != *\\* &&
         -d "$source_folder/.git" && -d "$target_base" &&
         ! -e "$target_folder" && ! -L "$target_folder" ]]; then
       cp -R --preserve=timestamps -- "$source_folder" "$target_folder" &&
           diff -qr -- "$source_folder" "$target_folder"
   else
       printf '%s\n' '移行元、親フォルダー、移行先名を確認してください。'
   fi
   ```

   `diff` に差分が出ず、コピーが成功したことを確認してから進みます。コピーに失敗した場合は、移行元を保持したまま [コピーと照合の詳細](docs/project-migration.md#2-ntfs-にコピーして照合する) を確認します。

4. **Windows の PowerShell** で移行先名を指定し、Git の状態を手順1と照合します。差が想定どおりだと確認してから VS Code で開きます。

   ```powershell
   $project = Join-Path (Join-Path $env:USERPROFILE 'LaTeX') 'my-paper'
   Set-Location -LiteralPath $project -ErrorAction Stop
   git status --short --branch --untracked-files=all
   git diff
   git diff --cached
   git remote -v
   ```

   ```powershell
   code --new-window $project
   ```

5. ローカルの VS Code ウィンドウでルート文書を開き、**Build LaTeX project** と **View LaTeX PDF** を実行します。既存の `latexmkrc` を使い、保存時の更新も確認します。以前の recipe が選ばれる場合や、コピー後にファイルモード差分が出る場合は [移行先の設定と確認](docs/project-migration.md#3-windows-で開いて構成を確認する) と [Git の照合手順](docs/project-migration.md#2-ntfs-にコピーして照合する) を参照します。確認が済んだら編集先を Windows 側に切り替え、元のフォルダーを [ロールバック用](docs/project-migration.md#ロールバック) に保持します。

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
