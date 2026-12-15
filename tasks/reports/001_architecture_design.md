# Task 001 — オフラインで使う astex の設計案

2026-12-14　**Review**（設計レビュー待ち）

**推奨案**　Windows のローカルウィンドウで LaTeX Workshop を動かし、保存時だけ `wsl.exe` から WSL の小さな Bash ラッパーを呼ぶ。取得済みの TeX Live を使ってビルドごとにコンテナを起動する。論文はまず WSL 側に置いたまま試す。開く操作から同期と認証を外す。

採用の条件は、Windows からの保存・PDF 再読込、SyncTeX の往復、診断位置、応答時間が独立サンプルで合格すること。特に **WSL 保存時の Windows ローカル動作と SyncTeX のパス解決は未実証**。Windows への移動や常駐化を先に要求しない。

[指示書](../001_architecture_design.md)と承認済みの[分離調査](000_environment_isolation.md)に基づく。現行コードと公開資料から確認した事実、提案、後続試験を以下で分ける。パス・名前は模式表記。今回の作業は調査と文書化に限り、製品の変更、ビルド、移行、性能測定を実施していない。

## 1. 現行アーキテクチャ（確認済み）

| 場所 | 現在の責務と挙動 |
|---|---|
| [環境リポジトリ](../../README.md) | 親の `.gitignore` は `/projects/` を除外。論文ごとに独立した Git リポジトリを持ち、GitHub または Overleaf の一方を同期先とする |
| [セットアップ](../../setup/install-wsl.sh) | Git・Docker の確認、条件付きで fzf・gh 等の導入、認証・Git 設定、Docker グループ、実行権限、共有リンク・PATH の整備を行う。開発側からの再実行にも共有設定への影響がある |
| [CLI](../../bin/astex) と [メニュー](../../bin/latex-menu.sh) | 実体の隣のスクリプトに menu / list / newproj / remove を振り分ける。作業ディレクトリの変更だけでは共有 CLI の参照先は変わらない |
| [新規作成](../../bin/new-latex-project.sh) | clone または init。既存設定を確認し、必要なら Dev Container・除外設定・rc を配布。既存の両形式の rc は保持。digest 固定の確認は既定が肯定で、選ぶと latest を pull し、RepoDigest を設定に反映する |
| [選択](../../bin/latex-select.sh) と [削除](../../bin/remove-latex-project.sh) | 選択は fzf → 状態・origin 確認 → 条件付き GitHub 認証・helper 設定と `git pull --rebase` → `code`。失敗や未コミット変更時はローカルで開くか確認。削除は直下名とリンクを検査し確認後に実行 |
| [Dev Container](../../templates/devcontainer/devcontainer.json) | TeX Live イメージ、Git feature、texlive ユーザーと UID 調整、拡張の導入を指定。LaTeX Workshop が onSave、先頭 recipe、PDF タブ、`build/` を担当。Task 000 で Windows 側の自動ビルド設定と差を確認 |
| [エンジン設定](../../templates/latexmkrc/) | pdfLaTeX と LuaLaTeX は PDF 直出力。pLaTeX と upLaTeX は DVI → dvipdfmx、各種 BibTeX と mendex を利用。recipe は `latexmk -synctex=1 -interaction=nonstopmode -file-line-error -outdir=build %DOC%`。エンジンを上書きしない |
| [既存テスト](../../tests/test_astex.py) | 一時領域に bin をコピーし、引数、リンク経由の振り分け、削除境界、選択・同期失敗を検査。Git・gh・code 等を模擬する。実際の Windows 連携・コンテナ・PDF の往復は対象外 |

## 2. 現行構成の問題点

- ファイルを開く前にネットワークや認証を待つ。失敗後に開けても、応答の遅い回線では編集開始が遅れる。rebase 途中の状態が残る場合もある。
- [WSL 拡張](https://code.visualstudio.com/docs/remote/wsl)は WSL に Server を導入する。Dev Container の再構築にも feature や拡張取得の経路がある。TeX Live がローカルにあっても、これらの準備は別に必要になる。
- 現在は拡張とコンパイラが同じファイル空間を見る。Windows に拡張を戻すと、入力、ログ、PDF、SyncTeX に異なる名前が生じる。UID 調整も自動では引き継がれない。
- worktree ごとに分かれるのは主にソースと projects。共有 CLI、Git 設定、Docker のタグ・ボリューム、VS Code のユーザー設定は残る。稼働中の本番コンテナは論文を読み書きできる。

## 3. 要求仕様と判定の優先順位

1. **必須**　準備済み PC では、外部ネットワーク、Git 認証、Remote WSL、Dev Container、VS Code Server がなくても開く・編集・保存・コンパイル・PDF 閲覧が成立する。WSL2 とローカル Engine を使い、Docker Desktop や Windows 側 TeX を要求しない。自動 pull はゼロ。
2. **必須**　4 エンジン、既存 rc、`build/`、プロジェクトごとの digest、複数ファイル、和文・空白、双方向ジャンプ、エラー・警告を維持する。GitHub・Overleaf を明示操作で引き続き使える。
3. **最適化**　必須条件と本番保護を満たす候補の中で、保存から表示までの遅延、移行作業、依存追加、復旧・保守の負担を比較する。速さだけで方式を決めない。

## 4. 方式の比較

### 4.1 Windows からビルドを呼ぶ方法

LaTeX Workshop の[公式 Wiki](https://github.com/James-Yu/LaTeX-Workshop/wiki/Install#using-docker)は標準 Docker 機能を実験的と説明する。以下は公開タグ v10.20.1 の静的調査。実際に起動する版での再確認が必要。

- [plan.ts](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/src/compile/plan.ts) は標準 Docker 有効時、通常 recipe の `latexmk` を同梱スクリプトに置換する。[Windows 用バッチ](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/scripts/latexmk.bat)は現在のディレクトリを `/data` にマウントして都度 run する。[プレースホルダー処理](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/src/utils/utils.ts)も Docker モードでは文書の絶対パスをファイル名に変える。
- [Docker の bind 元](https://docs.docker.com/engine/storage/bind-mounts/)は daemon 側で解釈される。Windows のカレントディレクトリを渡すだけでは WSL 内の Engine が読める Linux パスへの変換を保証できない。`docker.path` を `wsl.exe` に変えるだけでは、Docker のサブコマンドを実行するプログラムやディストリビューションの指定も足りない。

| 候補 | 堅牢性・保守 | オフライン・権限・所要時間 | パス・診断・SyncTeX・互換性 |
|---|---|---|---|
| 拡張標準の Docker 連携 | 自前コードが最少。Windows から docker 互換の呼び出し先が必要。同梱バッチの仕様に依存 | 調査版には `--pull=never`、`--network none`、UID 指定がない。毎回 run。digest 指定だけでは不在時の pull を防げない | `/data` と Windows の対応、UNC の cwd、サブディレクトリに課題。標準出力は返るが位置の変換は別途必要 |
| 通常 recipe → `wsl.exe` → docker を直接実行 | 固定の試験用パスなら短い。動的な mount、UID、digest、引用規則が各設定に分散 | 引数で禁止・権限指定が可能。WSL 起動と run のコストあり | WSL パスを先に用意する必要がある。出力変換・事前検査を増やすと recipe が複雑。比較用の最小構成 |
| 通常 recipe → `wsl.exe` → WSL ラッパー | 変換、検査、終了状態を CLI と共有。Bash の保守は必要だが拡張内部の Docker 呼出規約に依存しない | 取得禁止、通信分離、UID を一元化。WSL 呼出はビルドごとに1回。起動方式は交換可能 | 既存 rc と相対入力を維持。診断・SyncTeX の対応を同じ根から計算できる。Windows 実機試験が採用条件 |

**判断**　通常 recipe と WSL ラッパーを第一候補にする。標準方式を採用できるのは、既存構成だけでローカル Engine 接続、取得禁止、所有権、正しい往復を再現できる場合。専用 docker 互換コマンドの新設が必要なら、用途を絞ったラッパーの方が扱う引数が少ない。

### 4.2 コンテナの寿命

| 方式 | 利点 | 費用・故障時の扱い |
|---|---|---|
| [都度 run](https://docs.docker.com/reference/cli/docker/container/run/) | ビルドごとにイメージ、UID、mount が確定。`--rm` で終了後に破棄。`build/` の補助ファイルは残り、latexmk の差分ビルドが可能 | 作成・起動・破棄、フォントキャッシュ初期化が遅延候補。中断時にコンテナが終了したか検査する |
| [常駐 + exec](https://docs.docker.com/reference/cli/docker/container/exec/) | 起動と一部のキャッシュ準備を使い回せる。WSL 呼出、exec、TeX 処理、ファイル I/O は残る | PID 1 の存続、同時実行、古い mount・digest、WSL 再起動、放置時の消費を管理。プロジェクトごとに分離し、所有ラベル・実体・UID・digest が一致したときだけ再利用。終了・失効時の処理が必要 |

同じ mount と cwd を使えばパス変換と診断の要件は共通。まず都度 run。第12節の計測で起動費が支配的な場合だけ常駐を評価する。

### 4.3 保存先

[Microsoft のファイルシステム解説](https://learn.microsoft.com/en-us/windows/wsl/filesystems)は処理する OS と同じ側に置くことを性能面から勧める。今回は編集とコンパイルが別 OS にあるため、下表の性能・安定性は仮説を含む。

| 保存先 | Windows 編集・オフライン | Git・Docker・I/O | SyncTeX・移行負担 |
|---|---|---|---|
| WSL2 の Linux FS | Windows ローカルから WSL の UNC 経由。外部回線不要だが WSL 起動、UNC 許可、変更通知、PDF 再読込が条件 | 現行 WSL Git と Linux の権限を維持。Engine が直接 bind。多数の小ファイルを読む TeX に有利と予想 | UNC 名の正規化が必要。既存配置を保てるため最初に試す |
| Windows のローカル NTFS | ドライブパスで開け、WSL 停止中も編集と既存 PDF 閲覧が可能。オンライン専用ファイルは除く | WSL Git と Docker が DrvFS を通る。小ファイル負荷、大小文字、改行、実行ビット、[ACL・metadata](https://learn.microsoft.com/en-us/windows/wsl/file-permissions)を確認。Windows Git と交互に操作しない | ドライブと Linux パスの変換は必要。新規には選択肢。既存分の一括移動は不要 |
| 選択制 | どちらか一方を正本に登録。自動コピーや二重同期をしない | 保存先別の検査、Git 方針、試験が増える | 相対パス契約を共通化できるが保守対象は倍増。両方に需要と合格実績がある場合に限定 |

WSL 保存でローカル起動や PDF 更新に失敗したら、まず独立した Windows 側サンプルと比較する。どちらも不合格なら移行を保留する。

## 5. 推奨アーキテクチャと設計判断

### 5.1 起動と保存

```text
WSL の astex list / open ──→ Windows 版 VS Code（ローカルの workspace）
                                       │ .tex 保存 / 手動ビルド
                                       ↓
                           LaTeX Workshop の通常 recipe
                                       ↓
                           wsl.exe → WSL ビルドラッパー ← astex build
                                       ↓
                           ローカル Engine → latexmk + 既存 rc
                                       ↓
                         build/ の PDF・SyncTeX、ログ、終了状態
                                       ↓
                           PDF タブ・往復ジャンプ・問題パネル

明示したときだけ    astex sync → WSL Git → 選択した同期先
                    image の準備・更新 → レジストリ
```

- WSL の `code .` が Remote WSL に接続する経路を避ける。Windows 版の実行ファイルへ Windows 表記のローカル `.code-workspace` を明示して渡す。WSL リモート URI や Reopen in Container を使わない。Windows から直接開く経路も残す。コンテナや Git の準備失敗でエディタ起動を止めない。
- [ワークスペース設定](https://code.visualstudio.com/docs/configure/settings)は論文外に生成し、1プロジェクトにつき1つ。実行環境固有のパス・ディストリビューションはローカル専用。既存のフォルダー設定が優先される場合は競合を表示し、自動上書きしない。[UNC の許可](https://code.visualstudio.com/docs/setup/windows)を要する場合も共有設定を緩めない。
- `latex-workshop.` 以下で `docker.enabled=false`、`latex.autoBuild.run=onSave`、`latex.recipe.default=first`、`latex.outDir=build`、`view.pdf.viewer=tab`。`latex.recipes` と `latex.tools` に専用の通常 tool を指定する。意図しないホスト実行・再試行を避けるため `latex.build.enableMagicComments` と `latex.autoBuild.cleanAndRetry.enabled` は無効を候補とし、root 指定、自動清掃、外部 build 設定との干渉を試験する。
- [recipe の仕様](https://github.com/James-Yu/LaTeX-Workshop/wiki/Compile)に従い command は `wsl.exe`、args は `-d`、`<distro>`、`--exec`、`<WSL側のラッパー>`、`<登録キー>`、`%DOC_EXT_W32%` を個別に渡す案。最後は拡張子込みのルートファイル。編集中の子ファイルを直接ビルドしない。cwd の暗黙引継ぎ、`bash -c`、文字列連結、eval に依存しない。CLI も同じラッパーに合流する。
- stdout / stderr と失敗コードを Windows に返す。コンパイル失敗と WSL・Engine・イメージ不在を区別する。処理中の連続保存は同じ出力先で直列化し、最後の変更を取りこぼさない。拡張の待ち行列動作を調べ、必要なときだけラッパーにも排他を追加する。

### 5.2 同じファイルを3つの環境で識別する

プロジェクトの登録情報を基準に、Windows 表記 `W`、WSL 実パス `L`、コンテナ内 `/work` を1対1で結ぶ。例はプロジェクト直下にルート文書がある場合。

| 対象 | Windows ローカル | WSL | コンテナ |
|---|---|---|---|
| WSL 保存の根 | `\\wsl.localhost\<distro>\<path>` または対応する `\\wsl$` 表記 | `/<path>` | `/work` |
| Windows 保存の根 | `<drive>:\<path>` | 対象 distro の `wslpath` が返す実パス | `/work` |
| 子ファイル | `W\章 A\本文.tex` | `L/章 A/本文.tex` | `/work/章 A/本文.tex` |
| 出力 | `W\build\main.pdf` | `L/build/main.pdf` | `/work/build/main.pdf` |

1. 開くときに登録した根と distro を照合する。UNC は共有名と distro を検証し、ドライブはマウント位置を決め打ちしない。区切りを正規化し、パス要素単位で根からの相対名を得る。実体解決後も同じ根に収まることを確認し、別 distro、根外へのリンク、出力先の逸脱は拒否する。大小文字を一律変換しない。
2. `L` を `/work` に bind。ルート文書の親を作業ディレクトリ `D` とし、`./main.tex` のような相対名で従来の latexmk 引数を使う。出力は `D/build`。子の root 判定には include 関係や `% !TeX root` を使う。複数候補は明示選択し、サブフォルダーの root と親にしか rc がない場合は自動探索の差を確認する。必要なら明示した rc を一度だけ読む。rc の二重読込やエンジンの強制はしない。
3. **診断**　調査版の[ログ解析](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/src/parse/parser/latexlog.ts)は root の親から相対名を解決する。`./章 A/本文.tex:…` が第一候補。コンテナ絶対名が出る場合は既知のファイル部分だけを `D` 基準に戻し、行番号・日本語・警告の文脈を保持する。生ログは保持し、拡張が読む出力、`.log`、依存追跡用 `.fls` を別々に確認する。標準出力の変換だけで合格とはしない。

### 5.3 SyncTeX の往復を成立させる条件

**公開実装で確認**　[同期処理](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/src/locate/synctex.ts)では、順方向は外部 synctex を試し、失敗時に内蔵 JS に移る。逆方向は内蔵 JS を使う。[worker](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/src/locate/synctex/worker.ts)は PDF と同じ場所の `.synctex` を優先し、なければ `.synctex.gz` を読む。JS は両方向とも PDF の親から Input の名前を解決する。標準 Docker の外部順引きはファイル名部分を渡すため、同名の子ファイルにも注意が必要。

**設計**　まず Windows への TeX 導入なしで、`-synctex=1` の生成物をそのまま検査する。順方向はエディタ上のファイル実体と行から対応する PDF 位置へ、逆方向は PDF の選択位置から正しい元ファイル・行へ戻す。外部コマンド不在時に JS に移ることと、外部コマンドが存在する場合の結果を別々に見る。逆方向は外部コマンドの差し替えだけでは直らない。

| 記録例（仮定） | `D/build` 基準の結果と扱い |
|---|---|
| `../章 A/本文.tex` | 正しい子に解決できれば変更不要 |
| `./章 A/本文.tex` | `build` 以下を指す。実際の入力が `D` 基準と確認できたときだけ `../章 A/本文.tex` に対応付ける |
| `/work/章 A/本文.tex` | Windows では同じ実体を指さない。登録された mount 内の既知ファイルに限定して PDF の親からの相対名へ変換する |

**不一致時の順序**　実際の Input、文字コード、`.fls`、実体を突き合わせる。まず生成時の相対指定で直せるか調べる。不可なら元の圧縮ファイルを保持し、拡張向けに変換した同名の非圧縮版を別途生成する案を試す。既存イメージ内のツールを優先し、変換のためだけのホスト依存は増やさない。[形式上のバイトオフセット](https://man.archlinux.org/man/extra/texlive-doc/synctex.5.en)を壊す一括置換は避ける。タグ、位置、エンコーディング、オフセットを検証し、一時ファイルから置換する。前回の非圧縮版が新しい圧縮版を隠すため、生成物の所有と世代を管理し、失敗・中断後に古い対応でジャンプさせない。標準ライブラリ等の外部入力や曖昧な同名ファイルを論文へ誤対応させない。正しく扱えなければ採用保留。

### 5.4 イメージ、権限と更新

- 信頼できる TeX Live の `repository@sha256:<digest>` をプロジェクト単位で固定。既存 Dev Container の明示 digest はそのまま候補にする。タグしかない場合、ローカルの対象リポジトリの RepoDigest を提示し選択を求める。単なる image ID や別名の先頭要素で代用しない。JSONC・変数・Dockerfile・features を誤って解釈しない。単純に抽出できなければ明示入力とし、既存ファイルを実行・再生成しない。
- ネットワークを使う[取得・更新](https://docs.docker.com/reference/cli/docker/image/pull/)は明示操作で分離。取得後に4エンジン、フォント、必要パッケージ、文献・索引を確認し、合格後に固定値を切り替える。旧値とイメージを残し、共有 latest を付け替えない。開発中は既存リソースの変更・取得を行わず、未取得の経路は模擬する。
- 保存時は WSL のローカル Engine と固定参照の存在をローカル照会し、`--pull=never`、[`--network none`](https://docs.docker.com/engine/network/drivers/none/)、`--rm` を明示。前者は Engine の取得、後者のネットワーク設定はコンテナ内の通信を制御する。不在時は準備が必要な項目を表示し、別イメージに切り替えない。編集と最後の PDF 閲覧を許し、古い PDF を成功と表示しない。
- WSL ユーザーの UID:GID で実行し、書ける一時 HOME とキャッシュを確保する。まずプロジェクトを読み取り専用、事前作成した `D/build` だけ書込可とする案を試す。rc が別の出力を要する場合は個別に検討し、自動で書込範囲を広げない。NTFS では ACL も確認。全体 chown、root での再試行は避ける。

## 6. 改修後のディレクトリ構成案

```text
<development-worktree>/
  bin/                     既存 CLI とサブコマンド
  lib/                     パス検査、ビルド、同期、workspace 生成
  templates/
    devcontainer/          従来方式用に保持
    latexmkrc/  gitignore/ 既存テンプレート
    vscode/                個人情報を含まない workspace のひな形
  setup/                   従来の導入処理
  tests/fixtures/          合成した最小文書
  projects/                親 Git の除外領域
    <test-project>/        独立 Git、既存形式の rc、ソース、build/
  <isolated-local-state>/  開発専用の一時領域（論文・選択・削除の対象外）
```

開発時は worktree 内の一時領域に登録情報を置き、projects と Git の公開対象から外す。現行の除外規則はこの新領域をカバーしない。導入時は作成前に開発側の除外規則を用意し、`git check-ignore` で検証する。実行時のパスを共有テンプレートや論文 Git に書かない。固定値の可搬性が必要な場合だけ、論文側に digest だけの任意ファイルを導入する。既存プロジェクトへの追加は明示選択とする。

## 7. ファイル単位の変更候補（未実装）

| 種別 | 対象と予定 |
|---|---|
| 修正 | `bin/astex`、`bin/latex-menu.sh`、`bin/latex-select.sh` に起動・同期の分離とヘルプを反映。`bin/new-latex-project.sh` はローカル作成、clone、イメージ準備を切り分け、従来方式を選択可能にする。親の `.gitignore` にローカル登録領域を追加する |
| 追加 | `lib/build.sh`、`lib/paths.sh`、`lib/sync.sh`、`lib/workspace.sh`、`templates/vscode/astex.code-workspace.in`。小さい処理は共通化が必要になるまでまとめる。SyncTeX 変換は不一致の実証後だけ検討 |
| 保持 | `templates/latexmkrc/*`、`templates/devcontainer/*`、`templates/gitignore/*`、`setup/install-wsl.sh`。`bin/remove-latex-project.sh` の削除範囲を外部登録先に広げない |
| テスト・文書 | `tests/test_astex.py` の同期前提を移す。`tests/test_build.py` と小さな合成 fixture、Windows 手動試験手順、製品 README の準備・復旧手順を後続で追加 |
| 削除 | なし。現行方式は移行と切り戻しのため維持する |

新しい常駐サービス、Windows Docker CLI、TeX、PowerShell モジュール、jq、専用 VS Code 拡張を必須にしない。workspace 生成では JSON の正しいエスケープが必要。既存テストに使う Python 3 も実行環境の前提とは限らない。安全に生成できなければ、手動ひな形と標準ライブラリ利用の導入負担を比較して決める。

## 8. CLI と Git 同期の提案

以下は将来のコマンド名。開発時はすべて開発 worktree の `bin/astex` を明示する。

| 操作 | 予定する意味 |
|---|---|
| `menu` / `list` / `open <name>` | 従来の選択 UI と直接指定。既定は即時ローカル起動。Git、gh、Docker、疎通確認を呼ばない |
| `sync <name>` | WSL Git で一つの正規の upstream から明示的に取り込む。自動 push・再認証・helper 書換えなし |
| `list --sync` | 従来の「同期して開く」を選べる。同期成功時はそのまま起動、失敗時もローカルで開く選択肢を残す |
| `newproj` | ローカル作成だけならネットワーク不要。GitHub・Overleaf 等からの clone は明示選択。既存 rc、Git 設定、Dev Container を保持 |
| `build <root>` | エディタなしでも同じビルド契約を使う。コンパイルの成否を終了コードで返す |
| `image check / prepare / update` | 対象を選んでローカル確認、明示取得、候補更新を分ける。開く・保存する操作から取得は呼ばない |
| `remove [name]` / `--help` | 確認・リンク拒否・対象範囲を維持。外部登録は登録解除と実体削除を区別する |

**互換性の判断**　既存の list は同期を先に行うため、既定動作の変更をヘルプで告知する。同期時は dirty、状態取得失敗、競合中、upstream 不明なら更新せず理由を示す。通常は [`--ff-only`](https://git-scm.com/docs/git-pull) を明示し、分岐時に履歴を自動で書き換えない。従来の rebase は明示選択に限る案とする。失敗時に自動 reset・stash しない。GitHub または Overleaf の既存 remote、ブランチ、認証手段を尊重し、URL や資格情報はログに出さない。

DNS 失敗、回線断、認証切れでは無限再試行をせず、明示同期だけに待ち時間上限と中断手段を設ける。取得と作業ツリーへの反映を分け、反映中の強制終了を避ける。開いている文書の未保存変更は Git から見えないため、背後で自動 pull しない。Windows 側の Git 自動 fetch・拡張の認証要求も隔離 workspace で検査し、WSL Git との二重操作を避ける。

## 9. 既存環境と安全に共存する条件

- 本番の CLI リンク、インストーラ、Git 共通設定、シェル、WSL、Docker、既存ユーザー設定と拡張には触れない。開発用 CLI はテスト専用の登録先のみ許し、実体解決後に再検査する。
- 既存論文、HOME、Docker socket、既存ボリュームをコンテナへ渡さない。開発専用名 `astex-next-dev-<purpose>-<id>` とラベルを使い、衝突したら中止する。作成記録と ID が一致する開発物だけを片付ける。共有 Engine で高負荷な並列試験や一括削除をしない。
- Windows UI の試験は[専用データ・拡張ディレクトリ](https://code.visualstudio.com/docs/configure/command-line)で行い、必要な拡張は事前準備する。設定同期・拡張の更新と Git 認証を共有しない。別プロファイルだけで全体が分離されるとは扱わない。worktree 外の Windows 試験領域が必要なら、範囲の許可を得るまでその試験を保留する。
- ホストのネットワークは切断しない。Git・gh 等は一時設定と mock を使う。分離できない試験は必要性と影響を先に報告する。

## 10. 移行とロールバックの案（実施しない）

1. 移行前の練習は独立サンプルで行う。現物は全試験後の移行手順提示とユーザーの明示承認まで対象外とする。
2. 承認後は作業を静止し、未保存・未コミット・未追跡・未 push の内容を含め、Git 管理領域、rc、設定、固定値を非公開の退避先に保存して復元可能性を確認する。追跡ファイルだけの clone で代用しない。
3. 原位置のまま外部 workspace に登録する。`latexmkrc` / `.latexmkrc`、`.devcontainer`、`.vscode`、Git 設定・remote は維持。digest と実際の機能差を確認する。旧方式と新方式で同じ `build/` を同時に使わず、旧成果物を退避する。
4. 旧方式とページ・図・文献・索引、ジャンプ、権限、ソース差分を照合し、プロジェクト単位で切り替える。Windows 保存が必要になった場合だけ、別途コピーと検証を計画する。元を先に移動・削除しない。
5. 不合格時は新方式を止め、切替後の編集を保全する。新方式の登録と生成物だけを切り離し、必要に応じ退避した設定・成果物を戻して元の CLI と Dev Container で再確認する。古いバックアップで新しい原稿を上書きしない。

## 11. 技術的懸念と保留条件

| 懸念 | 検出方法と判断 |
|---|---|
| UNC からリモートへの自動切替、通知やファイルロック | ウィンドウの接続先と拡張の実行場所、保存イベント、表示 PDF の内容を観測。Server 必須ならその起動経路を不採用 |
| 文字化け、同名ファイルの誤選択、古い同期情報 | 実際の Input、JS と外部の経路、ファイル実体を照合。誤ジャンプや表示だけの成功は不合格 |
| 元イメージと派生イメージの違い | フォント、Git を呼ぶ rc、HOME、書込権限、キャッシュを確認。追加パッケージが必要なら不足を列挙し、保存時に取得しない |
| 拡張・VS Code 更新 | [更新機能](https://code.visualstudio.com/docs/configure/extensions/extension-marketplace)と実際の起動を分けて確認。準備済み版と復旧用パッケージを保持し、更新候補は独立環境で再評価。共有設定を変更しない |
| 起動失敗・中断・連続保存 | WSL 停止と Engine 停止を区別し、残存プロセス、終了状態、最新保存の反映を観測。共有 Engine は試験のため停止しない |

## 12. 技術検証計画（すべて未実施）

**段階 A — ビルド境界**　独立サンプル、同一の取得済み digest、同一の UID と rc を使う。WSL 内から直接実行した結果を基準に、通常 recipe 相当の引数でラッパーを経由した結果を比較する。4エンジン、文献、索引、再保存、固定値不在、権限不足、中断を検査。標準 Docker 案はまず引数を mock で採取し、意図しない pull や共有先への mount を排除できた構成のみ実測する。

**段階 B — Windows ローカル経路**　WSL 保存を先に検査。必要かつ許可された場合に同一の合成データを NTFS でも比較する。拡張ホストがローカル、対象 distro が正しい、保存後の PDF タブが最新、診断の行・ファイルが正しいことを確認する。順逆とも親・子・同名の別の子に識別可能な行を置く。正しいページ・該当箇所に移動し、逆方向も同じファイルの対応行に戻ること。外部 synctex 不在時、再ビルド直後、古い非圧縮版がある場合を分ける。

**段階 C — 起動費の切り分け**　次の測定値は計画であり実測値ではない。

- Windows の単調時計で保存→ツール開始→ツール終了→PDF の更新を測る。WSL 側では Docker 呼出全体とコンテナ内 latexmk の経過時間を別に取る。異なる OS の時計の絶対値を引き算しない。
- `wsl.exe` 経由の無処理、同じ mount・UID での無処理 run、実ビルドを分ける。初回、変更なし、1行変更、補助ファイルなしの全ビルドを区別。起動済み WSL で各条件を予熱後20回ずつ交互に測り、中央値・p95・失敗数を比較する。自然な初回起動は別記し、共有 WSL の停止やキャッシュ消去はしない。
- 仮の判断基準は、1行変更時に無処理 run の中央値が保存→表示の中央値の25%以上、かつ 0.5 秒以上なら exec 比較に進む。無処理 run は起動・終了費の近似で、TeX 固有の初期化を含まない。exec で表示 p95 が20%以上改善し、再起動・失効・片付けも合格した場合のみ常駐化を再検討する。これは設計上の目安で、利用者の要求値ではない。

**段階 D — オフライン**　コンテナの network none、取得禁止、ホスト側の Git・認証・取得コマンドの呼出記録を組み合わせる。DNS 不通、接続遅延、GitHub と Overleaf の片系停止、認証失効、更新通知を個別に模擬する。通常起動・保存は疎通待ちなし、明示同期だけが失敗し、編集中の内容を失わないこと。コンテナ隔離では Windows 側の通信断を証明できない。完全オフラインの最終確認は分離できる試験環境か自然な回線断で行い、未確認なら明記する。

## 13. テスト計画

| 層 | ケースと合格条件 |
|---|---|
| CLI 回帰 | 現行 unittest の help・不正引数・メニュー・リンク・削除保護を維持。従来の自動同期テストを明示同期側へ移す。通常 list / open は Git・gh・Docker 呼出0回、起動1回。dirty、remote なし、分岐、認証失敗、取消を確認 |
| 引数と境界 | 空白、日本語、括弧、複数のドット、UNC 別名、別 distro、似た接頭辞、リンク・親参照、無効な digest を表形式で検査。正しい argv と mount だけを許容し、異常時は対象外へ書かない |
| Docker 結合 | 4エンジン × 初回・差分、対応する文献・索引、DVI 経由を確認。PDF と同期情報が build に揃い、ホストから更新可能。取得禁止、イメージ不在時の非ゼロ終了、孤立リソースなし |
| Windows UI | 単一文書と分割文書、別階層の root、同名の子、和文・空白、連続保存、意図的な子の構文エラーと未解決参照。PDF 更新、往復、問題パネルでのエラー位置と警告表示、修正後の解消を確認 |
| 障害・復旧 | 実行基盤の不在は模擬。直前の成功と失敗を識別し、復旧後の保存で再開。更新候補、オフライン各条件、バックアップからの復元と切り戻しを合成データで確認 |

各試験の前後で本番への参照なし、共有設定・既存リソースへの変更操作なし、対象外の差分なしを確認する。結果は匿名化した条件、期待・実際、件数、所要時間、未検証範囲で記録する。公開ログに実パスや旧履歴への参照を含めない。

## 14. 後続タスクの分割案

[進捗表](../README.md)の依存順を維持する。以下は提案のみであり、各着手には個別の指示を要する。

| ID | 前提 | 到達点 |
|---|---|---|
| 002 | 001 承認 | 独立サンプルで段階 A と起動費の基礎測定。パス・出力・所有権・固定値の契約を決める |
| 003 | 002 | 段階 B・C。標準連携の比較、Windows ローカル起動、保存先と双方向ジャンプ、診断、表示遅延の採否を決める |
| 004 | 003 | 保存先と登録、CLI、同期分離、ローカル作成と明示取得の互換性を検証 |
| 005 | 004 | 段階 D。事前準備と更新、通信・認証障害からの復旧を検証 |
| 006 | 004 | 合成プロジェクトで既存設定の引継ぎと復元を練習。現物は移行しない |
| 007 | 003〜006 | 結合回帰、性能、オフライン、共存を総合判定。必須項目未達なら保留 |
| 008 | 007 | 試験結果に基づく導入・移行・ロールバック手順を提示 |
| 009 | 008 と明示承認 | 承認された対象に限り本番移行と復旧確認 |

## 15. 参照資料と確認範囲

2026-12-14 に参照。各節のリンクに加え、次の資料を判断に用いた。公開タグは調査対象を再現するためのもので、利用者の環境の版を示すものではない。

- LaTeX Workshop の [設定定義](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/package.json)、[recipe 選択](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/src/compile/recipe.ts)、[PDF と出力先の解決](https://github.com/James-Yu/LaTeX-Workshop/blob/v10.20.1/src/core/file.ts)、[PDF ビューア](https://github.com/James-Yu/LaTeX-Workshop/wiki/View)。Wiki と実装の差は実装を基準に試験する。
- Microsoft の [WSL コマンド](https://learn.microsoft.com/en-us/windows/wsl/basic-commands)、[VS Code workspace](https://code.visualstudio.com/docs/editing/workspaces/workspaces)。Windows と Linux で実行する処理、および設定の保存先を区別した。
- [latexmk マニュアル](https://manpages.debian.org/unstable/latexmk/latexmk.1.en.html) の出力・補助ディレクトリと設定ファイル。採用イメージの挙動は実機で照合する。
