# Task 000: Environment Isolation 調査報告

- 調査日: 2026-12-14（Asia/Tokyo）
- 状態: Review（ユーザー確認待ち）
- 対象: Task 000 のみ。Task 001 以降には未着手。
- Task 000 の変更対象: 本報告書と `tasks/README.md` の進捗のみ。
- 公開版: Task 000a により個人環境の識別情報を匿名化した。記載した事実は Task 000 調査時点のもの。

## 1. 結論と表記

**確認済みの事実**: 開発用 worktree と本番用 worktree は別ディレクトリ・別ブランチである。一方、Git の共通管理領域、インストール済み CLI、Docker Engine、認証・ユーザー設定、VS Code の拡張機能保存先は共有される。稼働中のコンテナには既存論文プロジェクトの書き込み可能な bind mount がある。

**運用上の判断**: ソース編集は分離されているが、CLI の全操作が安全に分離されているわけではない。共有設定を変更する処理と既存プロジェクトへの参照を避け、テストファイル・外部コマンドの副作用・Docker のマウント等を追加分離する必要がある。VM、別 Docker Engine、Docker Desktop の追加は現時点では不要と判断する。

**推測・限界**: インストーラの過去の実行はリンクとシェル設定のマーカーから推測できるが、実行履歴は未確認。稼働環境はユーザーの執筆により変化しうる。

公開版では `<production-worktree>`、`<development-worktree>`、`<windows-user-home>` を実パスの代わりに使う。`<project-a>` 等は対応関係を示す匿名名であり、実行用の値ではない。`~/bin`、`.git`、`vscode` など、実装・標準機能を説明する一般的な名前は維持する。

## 2. 現在の環境構成

| 対象 | 確認結果（個別の識別情報は省略） |
|---|---|
| 開発 worktree | `<development-worktree>`、`feature/standalone-docker` |
| 本番 worktree | `<production-worktree>`、`main`（`origin/main` を追跡） |
| OS・カーネル | Ubuntu、WSL2 カーネル |
| Docker | `/usr/bin/docker`、context `default`、`unix:///var/run/docker.sock` |
| Docker Server | Docker Engine - Community、linux/amd64、データ `/var/lib/docker` |
| Windows VS Code 起動入口 | `<windows-user-home>/AppData/Local/Programs/Microsoft VS Code/bin/code` |

Docker Desktop の稼働有無は未確認。参照した接続先では WSL2 上の Docker Engine が利用できた。通常の sandbox 内ではソケットへのアクセスが拒否されたため、許可された読み取り専用照会のみ権限付きで実行した。sudo、daemon 起動・停止、設定変更は行っていない。ホスト名、OS・ツールの詳細なビルド番号などは公開の必要がないため省略した。

## 3. Git worktree による分離

- 開始時、両 worktree の状態表示に変更はなかった。本番側は `git --no-optional-locks` を使い index の任意更新を避けた。
- 開発側の個別管理領域は `<production-worktree>/.git/worktrees/<development-worktree-name>`。共通領域は `<production-worktree>/.git`。
- ファイル、index、HEAD は worktree ごとに分かれる。objects、通常の refs・ブランチ、repository config、共通 hooks は共有する。Git のグローバル設定・認証も分離されない。
- 両側の `.gitignore` は `/projects/` を除外する。`git check-ignore -v projects/` で確認した。追跡除外は書き込み防止ではない。
- `bin/`、`setup/`、`templates/` の全ファイルの SHA-256 は両 worktree で一致した。`git diff main --stat -- bin setup templates .gitignore README.md` も空だった。
- Task 000 では共通 Git 管理領域の変更、commit、push、merge、rebase、fetch を行っていない。

## 4. CLI のインストール状況と影響範囲

### 確認済みの事実

- `command -v astex` と `type -a astex` の解決先は `~/bin/astex`。PATH の同じディレクトリの重複により同一コマンドが複数回表示された。
- `~/bin/astex` は `<production-worktree>/bin/astex` へのシンボリックリンク。
- `bin/astex` は `readlink -f` で実体を解決し、隣の menu / select / new / remove スクリプトを実行する。作業ディレクトリだけを開発側に移してもインストール済み CLI の参照先は変わらない。
- PATH にユーザー bin、Windows VS Code の bin、WSL VS Code Server 拡張の bin が含まれる。`.bashrc` の latex-dev 用マーカーの存在も確認した。設定は source せず、変更していない。

### インストーラの静的調査

`setup/install-wsl.sh` は実行していない。ソースには次の変更経路がある。

| 処理 | 影響範囲 |
|---|---|
| projects 作成・bin の実行権限付与 | 実行元リポジトリ |
| `~/bin/astex` のリンク作成・確認後置換 | 共有 CLI の参照先 |
| 対象リポジトリを指す旧 CLI リンク削除 | `texmenu` / `texproj` / `texnew` |
| `.bashrc` の touch・PATH ブロック追記 | シェル起動設定 |
| apt 導入、keyring / repository 登録 | WSL のパッケージとシステム設定 |
| `gh auth login` / `gh auth setup-git` | 認証情報・Git credential helper |
| 未設定時の Git global identity 設定 | Git グローバル設定 |
| 必要時の docker group 作成・ユーザー追加 | OS のグループ・Docker 利用権限 |

開発側からの実行でも共有領域は分離されないため、インストーラを開発用の準備に使わない。

## 5. プロジェクトの管理と分離

| 用途 | 保存先・状態 |
|---|---|
| 既存プロジェクト | `<production-worktree>/projects/`。実ディレクトリ |
| 確認した既存プロジェクト | `<project-a>` と `<project-b>`。実ディレクトリで、各々独立した `.git/` がある |
| 開発用の自然な保存先 | `<development-worktree>/projects/`。調査時点では未作成 |

各スクリプトは自身の配置からルートを求め、`$LATEX_ROOT/projects` を使用する。保存先を上書きする環境変数の処理は確認できなかった。開発側 `bin/astex` の直接実行なら保存先は開発側となるが、共有認証や Docker への副作用は残る。

既存プロジェクトはディレクトリ・`.git` の存在と Dev Container 設定の必要項目のみ読んだ。本文、remote URL、認証情報を取得せず、プロジェクト内の Git 同期・status・書き込みは実施していない。

将来の検証には開発側 `projects/astex-next-test-<purpose>` に独立した最小サンプルを作る。本番論文の clone、コピー、symlink、bind mount は使わず、実体が開発 worktree 内にあることを確認する。

## 6. Docker の共有リソース

- イメージは9件。`texlive/texlive:latest`、Dev Container 派生6件、hello-world、CUDA のイメージがあった。個別 ID と詳細タグは省略した。
- TeX Live のローカル image ID / RepoDigest を取得できた。既存の一方のプロジェクトの固定 digest と一致し、他方は別の固定 digest を指定していた。後者の元イメージ単独のローカル存在までは確認していない。

| 匿名化した識別名 | 状態・共有対象 |
|---|---|
| `<container-a>` | 稼働中。`<project-a>` 用の派生イメージ。既存プロジェクトを `/workspaces/<project-a>` に RW bind mount |
| `<container-b>` | Exited (0)。`<project-b>` 用の派生イメージと既存プロジェクトの RW bind mount 設定 |
| `<container-c>` | Exited (0)。過去の `<project-c>` 用の派生イメージと RW bind mount 設定。対応ディレクトリは今回の一覧にはなかった |
| `<container-d>` | Exited (0)。hello-world、マウントなし |

- ボリュームは2件。標準名 `vscode` は上記3つの Dev Container の `/vscode` に共有され、プロジェクト固有の `<workspace-state-volume>` は稼働中コンテナの `/workspaces` にマウントされる。
- Dev Container に Wayland ソケットの bind mount 設定がある。ユーザー ID とソケット識別子は省略した。
- ネットワーク一覧は標準の `bridge`、`host`、`none`。コンテナ設定は `bridge` を参照する。IP、MAC、ネットワーク ID は省略した。

**判断**: Docker の名前空間、タグ、ボリュームは worktree で分離されない。開発では既存 `vscode` を再利用せず、将来作るリソースに `astex-next-dev-<purpose>-<id>` 等の名前を付ける。作成前の衝突確認と作成 ID の記録を行い、削除時は記録と照合する。

既存 TeX Live の読み取り再利用は可能。取得済み ID / digest を明示し自動 pull を無効にする。書き込みマウントは独立サンプルだけに限定し、Docker socket、HOME、本番 worktree、既存ボリュームを渡さない。Engine・ホストの負荷は共有するため、試験の並列度・CPU・メモリを抑える必要がある。今回はコンテナの作成・exec・停止、image pull/build/tag、ボリューム・ネットワーク作成を行っていない。

## 7. VS Code の構成と分離

**確認済みの事実**:

- Windows のユーザー設定領域に `settings.json` と `profiles/` が存在する。選択して読んだ設定は outDir=`build`、PDF viewer=`tab`、autoBuild=`never`。
- Windows の拡張領域に Remote WSL、Dev Containers、LaTeX Workshop、OpenAI.chatgpt 等が存在する。有効化状態・ロード中の版の保証ではない。
- WSL の `~/.vscode-server/extensions/` に OpenAI.chatgpt が存在する。`~/.vscode-server/data/Machine/` は存在し、その直下に `settings.json` はなかった。
- 両既存プロジェクトに `.devcontainer/devcontainer.json` があり、`.vscode/settings.json` はなかった。
- テンプレートと両既存プロジェクトの設定は、`remoteUser=texlive`、git feature、LaTeX Workshop / OpenAI.chatgpt を指定。コンテナ向けは autoBuild=`onSave`、outDir=`build`、viewer=`tab` で、ユーザー設定と差がある。
- Docker のマウントと `vscode` ボリュームから本番 Dev Container の利用を確認した。

**推奨運用（未実施）**: まず開発 worktree と独立テストプロジェクトだけを開き、ユーザー設定・既存拡張は変更しない。必要なプロジェクト設定は開発側だけで管理する。今回は VS Code を新たに起動していない。

設定変更が必要な段階では開発用プロファイルを明示して別ウィンドウを使う。ただしプロファイルは拡張実体、WSL Server、Docker、認証の完全分離を保証しない。必要に応じて専用 `--user-data-dir` / `--extensions-dir` を検討し、Windows / WSL のパス解釈と Remote WSL の server 保存先・対応オプションを実機確認する。既存 Server の削除・再インストールや共有拡張の変更を分離手段にしない。

## 8. 既存環境に影響しうる操作・禁止事項

| 操作 | リスク・開発時の扱い |
|---|---|
| PATH 上の `astex` | 本番側を操作する。開発側 `bin/astex` を直接指定する |
| `list` / menu の既存プロジェクト選択 | `git pull --rebase`、認証・credential helper 更新、VS Code 起動の経路がある |
| `newproj` | clone / init、設定コピー、既存 Dev Container 設定の確認後置換、既定 Y の image pull 等がある |
| `remove` | projects 内を確認後 `rm -rf`。本番側では開発目的で実行しない |
| インストーラ・共有リンク変更 | シェル、Git、認証、OS、CLI へ作用するため禁止 |
| 既存コンテナの exec・停止・再構築、既存ボリューム利用 | 論文や Server 状態へ作用しうるため禁止 |
| 共有タグ更新・既存 Docker リソースの変更・削除 | 禁止。`docker system prune` 等も禁止 |
| ホストネットワーク切断・Docker / WSL 設定変更 | 禁止。オフライン試験は将来コンテナ単位で分離する |
| Git global config・認証・共通 hooks 変更 | worktree 外へ作用するため禁止 |
| 本番・既存論文への書き込み・同期 | 禁止。main 変更、未承認の commit / push / merge / rebase も行わない |

## 9. 推奨手順と追加分離

1. 開始時に作業ディレクトリ、ブランチ、worktree、変更一覧を確認する。
2. 開発側の `bin/astex` を直接指定する。当面、共有先への開発 CLI インストールは不要。必要なら worktree 内のラッパーに限定する。
3. テスト用 projects を開発側に独立作成し、本番へのリンクを使わない。`newproj` を安全な fixture 作成と無条件には見なさない。
4. Git・gh の試験はプロセス単位の一時 HOME / XDG 設定領域、Git 一時設定、コマンド mock を使う。HOME だけで既存 credential helper や環境変数まで分離できたとは判断せず、認証・同期は原則 mock 化する。
5. Docker 試験は必要になった時に専用名、作成記録、独立サンプル、取得済みイメージを使う。ホストのネットワークは変更しない。
6. VS Code の共有設定を変更する検証には、追加の設定領域分離を先に確認する。
7. cleanup は作成記録に基づく開発リソースだけ。本番反映・移行は別途承認を要する。

追加分離は必要だが、今回その構築は行わず運用条件を整理した。

## 10. 後続タスクへの引き継ぎ（未着手）

- 配置による projects 分離と、認証 helper 更新・自動同期・image pull の副作用を別々に考慮する。
- 実際のインストール先は `~/bin`。移行までは既存リンクを維持する。
- 本番 Dev Container、固定 digest、プロジェクトの latexmkrc 等を維持する。
- オフライン検証に image / feature / VS Code Server / 拡張の暗黙の取得を混入させない。
- 既存ボリュームを共有せず、開発用 Docker リソースとサンプルで検証する。
- 方式比較、コンパイル試験、VS Code 設定変更、移行・ロールバック具体化は今回の対象外。

## 11. Task 000 で実行した調査と結果

以下は公開用に匿名化したコマンド表記・結果要約である。プレースホルダーは実行時の値を置換しており、そのまま実行するコマンドではない。生の出力、個人環境の完全な PATH・ハッシュ一覧等は掲載しない。

| コマンド・読み取り調査 | 結果 |
|---|---|
| `pwd`、`git status --short --branch`、`git worktree list` | 指定 worktree・branch、初期変更なし |
| `cat` で AGENTS、Task 000、進捗を確認 | 制約・成果物・Review 条件を確認 |
| `rg --files --hidden`（後続タスク等を除外） | 対象スクリプト・テンプレート・テストを特定 |
| `git rev-parse --show-toplevel --git-dir --git-common-dir` | 個別・共通 Git 領域を確認 |
| `git --no-optional-locks -C <production-worktree> status --short --branch` | main、変更表示なし |
| `command -v astex`、`type -a astex`、`printenv PATH` | CLI と PATH の解決関係を確認 |
| `ls -l ~/bin/astex`、`readlink -f ~/bin/astex` | 本番側へのリンクを確認 |
| 製品コード・README・テンプレート・既存テストの `cat`、`rg -n`、`sed -n` | 保存先、共有設定変更、同期、削除、pull を静的確認。大きい出力の表示省略は検索・抜粋を併用 |
| 両側の `git check-ignore -v projects/` | `/projects/` の除外に一致 |
| `git diff main --stat -- bin setup templates .gitignore README.md` | 差分なし |
| Python pathlib / hashlib による両側 bin/setup/templates 比較 | 全対象の SHA-256 一致 |
| Python pathlib による projects と設定・拡張領域の存在確認 | 第5・7節の構成を確認 |
| Python JSON 読み取りによる既存 Dev Container 設定の必要項目抽出 | 固定 digest とコンテナ向け設定を確認 |
| `command -v code`、`uname -r` | Windows CLI と WSL2 を確認 |
| `.bashrc` のマーカー有無、VS Code の必要設定だけの抽出 | 設定を変更せず確認 |
| `command -v docker`、`docker context show`、`docker version --format ...` | 初回は socket permission denied、終了コード1 |
| 権限付き `docker version` / `docker info` の必要項目照会 | Engine 情報取得成功 |
| 権限付き `docker image ls` / `container ls -a` / `volume ls` / `network ls` の限定 format | イメージ9件、コンテナ4件（稼働1件）、ボリューム2件、ネットワーク3件 |
| 権限付き `docker container inspect <container-a> ... --format ...` | image・mount・network のみ。Env 等の全体 dump を避けた |
| 権限付き `docker image inspect texlive/texlive:latest --format ...` | image ID / RepoDigest を確認 |

インストーラ、CLI 通常操作、既存テストスイート、コンパイル、オフライン試験は未実行。調査タスクのため実装テストは追加していない。

Task 000 の文書作成後、`git diff --check` は成功。変更ファイルの許可リスト、報告書の節構成、製品ファイルのバイト一致、開発 projects 未作成、製品・Task 000 指示書の差分なしを確認した。本番 Git 状態と CLI リンクも再確認し維持されていた。

## 12. 未確認事項・限界

- Windows の起動中ウィンドウ、選択プロファイル、実効設定、拡張の有効化・コンテナ内の版は未確認。コンテナ exec は避けた。
- WSL 登録 distribution 名、Windows ショートカットの実物、Docker Desktop の有無、daemon の起動方法は未確認。
- Git 設定・認証・鍵の内容は取得していない。共有関係とコード上の変更経路のみ確認した。
- 別固定 digest の単独利用可能性、イメージ内の全ツール、オフラインコンパイルは未検証。
- 独立 VS Code プロファイル / データ領域と Remote WSL の分離効果は未検証。
- 本番本文の事前事後比較はしていない。非変更の根拠は、既存環境を読み取り専用で扱ったことと作業差分の確認。
- Docker の再列挙による状態比較は未実施。呼び出しは全て照会のみ。

## 13. Task 000 の完了確認

指定 worktree・branch を確認し、本番構成、共有リソース、危険な操作、安全な検証条件を整理した。Task 000 では報告書と進捗だけを変更し、製品、本番論文、共有設定、Docker リソースは変更していない。Task 000 時点では commit / push / merge / rebase は行わず、Task 001 以降にも着手していない。後日の公開文書・履歴の匿名化作業は Task 000a の報告書で扱う。
