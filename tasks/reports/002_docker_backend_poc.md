# Task 002 — Docker Backend PoC

2026-12-15　**Review**

WSL2 の既存 Docker Engine と取得済みの固定 TeX Live イメージで、都度 `docker run` する方式が合成文書に対して成立した。読取専用のソースと書込可能な `build/` を分けた状態で、4エンジンの初回・差分ビルドと Windows の `wsl.exe` 経由の実行を確認した。次段階ではこの方式を基準にし、Windows 版 LaTeX Workshop での表示とジャンプを実機で検証する。

- [タスク指示書](../002_docker_backend_poc.md)
- [Task 001 設計](001_architecture_design.md)
- [PoC の再現手順](../poc/002/README.md)

## コンパイルと PDF の検査

同じ取得済みの digest を全ケースに使い、既存の4種の `latexmkrc` を設定済み合成文書に個別にコピーした。新規ビルドでは補助ファイルなし、再ビルドでは同じ `build/` を使用した。TeX のログ先頭でエンジンを判別し、イメージ内の Ghostscript で生成 PDF から文字を抽出した。抽出時の空白と参考文献の大文字・小文字の差を正規化してから照合した。

| エンジン | 初回の PDF | 変更なし | 子文書の1行変更 | 既存 rc と読取専用ソース |
|---|---|---|---|---|
| pdfLaTeX | 合格 | 合格 | 合格 | 合格 |
| LuaLaTeX | 合格 | 合格 | 合格 | 合格 |
| pLaTeX | 合格（DVI → PDF） | 合格 | 合格 | 合格 |
| upLaTeX | 合格（DVI → PDF） | 合格 | 合格 | 合格 |

全エンジンで同名の子文書2件の本文、引用番号 `[1]`、参考文献の題名・誌名、索引語を PDF から確認した。`build/` に PDF、SyncTeX、文献・索引と補助ファイルが揃った。変更なしでは latexmk が実行不要を返し、PDF の更新時刻も同じだった。1行変更後は新しい文言を含み、元の文言が消えた。合成文書の本文は ASCII。和文を含むホスト側パスは試したが、日本語本文・索引の品質や本番固有の rc は試験していない。

## Windows からの呼び出し

| 検証 | 結果 |
|---|---|
| `wsl.exe --distribution <distro> --exec` | 合格。実際の Windows 実行ファイルを WSL Interop から起動し、指定 distro の Bash を実行 |
| `\\wsl.localhost\<distro>\…` と `\\wsl$\<distro>\…` | 両方合格。日本語・空白・括弧を含む同じ合成プロジェクトをビルド。別 distro の UNC は拒否 |
| パス変換と Windows からの閲覧 | WSL パス → Windows UNC → WSL パスの往復が合格。Windows PowerShell から生成 PDF を UNC 経由で開いて先頭バイトを読めた |
| ドライブパス | `wslpath -u` に渡し、試験領域外のシステムドライブ上のパスを拒否することを確認。ドライブに置いた文書のビルドは未検証 |
| 終了コード・標準出力・標準エラー | 合格。正常時は latexmk の標準出力と計時の標準エラーを個別に取得。新規の失敗用文書では診断と終了コード `12` が WSL 内と Windows 経由で一致 |
| Windows 版 VS Code | 未検証。Windows 側のファイル読取までを今回の予備確認とした。隔離ウィンドウでのローカル起動確認、保存通知、PDF 更新は Task 003 の候補 |

Windows 向けの引数は個別に渡す。PoC は UNC の distro を照合し、Windows ドライブ形式は `wslpath` に委ねる。WSL 側で解決した実体を試験領域と照合する。LaTeX Workshop の recipe からの渡り方と `%DOC_EXT_W32%` の値は実際の拡張で検証する。

## オフラインとファイル境界

| 検証 | 結果 |
|---|---|
| ローカル Engine | 合格。WSL2 上の Linux Engine の応答を Unix ソケットで確認し、ラッパーも `--host unix:///var/run/docker.sock` を指定 |
| 固定 digest、取得禁止 | 合格。ローカルの RepoDigest を渡し、`--pull=never` を常に指定。不在の digest はローカル照会で終了コード `2`、pull を行わない旨の診断を確認 |
| ネットワーク | 合格。全 run に `--network none`、rc 内からインターフェースが loopback だけであることを確認。ホストを無通信状態にした試験や Windows 全体の通信監視は未実施 |
| UID/GID | 合格。4エンジンの生成物が実行 WSL ユーザーと同じ UID/GID |
| HOME、キャッシュ | 合格。コンテナ内の tmpfs で HOME・XDG キャッシュに書けた。TeX Live の可変データも一時領域を指定。ホスト HOME・既存ボリュームは渡していない |
| 読取専用ソース、書込可能な出力 | 合格。合成 rc からソース直下への書込は失敗し、同じ rc から `build/` への書込は成功。公開 rc テンプレートで書込範囲の拡張は不要だった |
| ルート外へのアクセス | 合格。隣接する合成ファイルと Docker ソケットがコンテナから見えないこと、直下の出力をシンボリックリンクに置換すると起動前に拒否することを確認 |
| 終了・中断 | 合格。TeX エラーの終了コードと診断を取得。稼働中の専用コンテナを使った `SIGINT` と `SIGTERM` ではそれぞれ `130` と `143` を返し、対応するコンテナは残らなかった |

プロジェクトと `build/` は別々に bind mount する。サブマウントの自動取込みを無効にした。Docker の bind 元は daemon が解釈するため、Windows のパスは Docker に渡す前に変換する。[Docker bind mount の仕様](https://docs.docker.com/engine/storage/bind-mounts/)

今回の信号試験は WSL 内で実行中のラッパーに信号を送った。Windows 側からのプロセス強制終了、SIGKILL、WSL や daemon が停止した場合、同時ビルドは未検証。PoC の mount と rc は管理下の合成文書向け。入力やプロジェクトを実行中に置換する運用は対象外。

## 性能

初回、変更なし、子文書1行変更の順。各エンジンの機能試験における単発計測で、単位は秒。ラッパー全体は WSL 側で Python が測定し、latexmk はコンテナ内の Bash の `time` で測定した。

| エンジン | ラッパー全体（各 n=1） | うち latexmk（各 n=1） |
|---|---:|---:|
| pdfLaTeX | 1.051 / 0.282 / 0.507 | 0.815 / 0.053 / 0.262 |
| LuaLaTeX | 7.500 / 0.301 / 6.507 | 7.236 / 0.055 / 6.258 |
| pLaTeX | 1.013 / 0.264 / 0.558 | 0.785 / 0.051 / 0.331 |
| upLaTeX | 1.060 / 0.288 / 0.549 | 0.809 / 0.052 / 0.320 |

同じ pdfLaTeX サンプルと固定イメージで、WSL と Engine が起動済みの状態から、1回予熱して20サイクルを直列に実行した。サイクルごとに `build/` を作り直して初回を測定し、無変更と1行変更を続けた。全測定で失敗は0件。p95 は昇順の19番目（nearest rank）。単位は秒。

| 測定区間 | n | 中央値 | p95 |
|---|---:|---:|---:|
| wsl.exe to true | 20 | 0.139 | 0.160 |
| WSL noop wrapper | 20 | 0.235 | 0.256 |
| docker run noop | 20 | 0.182 | 0.203 |
| clean: wrapper | 20 | 1.062 | 1.118 |
| clean: docker run | 20 | 1.008 | 1.060 |
| clean: latexmk | 20 | 0.832 | 0.863 |
| unchanged: wrapper | 20 | 0.298 | 0.315 |
| unchanged: docker run | 20 | 0.241 | 0.255 |
| unchanged: latexmk | 20 | 0.053 | 0.054 |
| one-line: wrapper | 20 | 0.499 | 0.536 |
| one-line: docker run | 20 | 0.447 | 0.486 |
| one-line: latexmk | 20 | 0.268 | 0.292 |

`wsl.exe to true` は WSL から起動した Windows プロセスが明示 distro の `/bin/true` を実行して戻る時間。VS Code の保存や PDF 表示を含まない。`docker run noop` は同じ mount・UID・一時領域・制限を使うコンテナの起動から終了まで。ラッパー全体にはパス検査とイメージ照会が含まれる。プロセスを冷間起動させるために共有 WSL や Engine を停止する試験はしていない。

**判断**　都度 run を維持する。無処理 run の中央値は **0.182 秒**で、1行差分のラッパー全体の約36%だが、Task 001 の起動費の目安である0.5秒には届かなかった。保存から表示までの母数は Task 003 で測る。LuaLaTeX は今回の単発の差分ビルドで latexmk 内に約6.3秒を費やした。一時 HOME・キャッシュへの初期化は要因候補であり、常駐化でどこまで改善するかは未測定。体感待ち時間が問題になる場合は LuaLaTeX のキャッシュの影響を分離して測り、開発専用のキャッシュと常駐方式を比較する。

## Task 003 への引き継ぎ

- **SyncTeX**　4エンジンとも、入力は `/work/./main.tex`、`/work/./parts/detail.tex`、`/work/./parts/other/detail.tex`。補助ファイルも `/work/build/main.aux` 等の絶対名で記録された。PDF の親 `build/` からパスを解釈する拡張版では、この絶対名を Windows 上のソース実体に解決する処理が必要。比較候補は `/work` と Windows ワークスペースの対応と、PDF の親基準の `../parts/detail.tex`。同名の子を basename でまとめない。今回 SyncTeX の変換・ジャンプは実施していない。
- **ログと依存関係**　`.log` には `(./parts/detail.tex)` と `(./parts/other/detail.tex)` が出た。`.fls` は `PWD /work`、`INPUT ./parts/detail.tex` 等。エンジンにより先頭の `./` がない同一入力も出る。診断ではルートの親を基準にする候補を試し、依存追跡では `PWD` と入力を合わせて解決する。子ファイルにエラーを作り、問題パネルでファイルと行を確かめる。
- **エディタとの結合**　Windows 版 VS Code が WSL 上の UNC をローカルとして開くこと、拡張がローカルで稼働すること、保存後の PDF 更新、親子両方向のジャンプ、和文と空白のファイル名、異なるルート階層と複数ワークスペースを独立環境で検証する。ビルド中断が Windows から同じ経路で伝わるかも別途確認する。
- **互換性の境界**　PoC はルート文書の親を mount の根にした。プロジェクト根より下に root があり、親の rc・素材が必要な構成は未検証。必要に応じて登録したプロジェクト根とコンパイル cwd を分ける。

## 変更範囲と確認

Task 002 の指示書、PoC と合成文書、報告書、進捗表を追加・更新した。実行時の PDF、ログ、パス、ローカルイメージの識別子、distro 名は公開対象に含めていない。既存 astex・製品 CLI・インストーラ、main と本番 worktree の状態、共有設定に対する修正はない。Task 003 は Planned のまま。コンテナは Task 002 専用の一時名とラベルを付け、既存イメージは読取・実行に使用した。最後の境界試験の前後でコンテナ、イメージ、ボリューム、ネットワークの一覧が一致し、Task 002 のコンテナが0件であることを確認した。
