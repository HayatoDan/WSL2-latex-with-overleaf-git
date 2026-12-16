# Task 003 の再現手順

開発 worktree のルートで、WSL の一般ユーザーとして実行する。既存 Docker Engine、ローカルの TeX Live イメージ、WSL の Python 3、Windows の VS Code と LaTeX Workshop の既存インストールを使う。LaTeX Workshop が複数の版でインストールされている場合は、`prepare --extension-version <version>` で試験対象を指定する。試験用の Git コマンドには WSL Git と Git for Windows を使う。

```bash
python3 -B tasks/poc/003/lab.py prepare
python3 -B tasks/poc/003/lab.py measure --samples 20
python3 -B tasks/poc/003/check.py
```

準備は WSL の `projects/astex-next-task003/` と Windows のユーザー一時領域の `astex-next-dev-003-<id>` に書き込む。前者に構成 A、後者に構成 B と専用の VS Code データ・拡張領域を作る。設定例の distro とラッパーのパスは専用プロファイル内で展開される。ダイジェストは取得済みの `texlive/texlive:latest` の対応 RepoDigest から一つに決め、セッション全体で固定する。公開ファイルの設定例には実行時の値が入らない。Windows 領域への書き込みには実行環境の許可が必要。

`measure` は最小文書と12章の合成文書を対象に、予熱後の初回・無変更・1行変更を両配置で測る。`--workload minimal` または `--workload paper` で絞れる。`check.py` は4エンジンの PDF、出力、隔離、中断、イメージ不在、ローカル Git を検査する。計測、検査、GUI 試験は順に実行する。

## GUI 試験

Windows 版 VS Code を B（NTFS）、A（WSL2）の順に試す。準備済みのセッションで GUI だけを再試験する場合は以下のコマンドから始める。自動試験は VS Code のテストランナーで既存拡張を開き、手動ビルド、子ファイル保存、PDF タブの再読込通知、SyncTeX の照合と逆方向のエディタ位置、問題パネル用の診断を観測する。拡張の内部 API に依存する試験なので、対象版が変わった場合は手動項目も使う。実際のキーボード・マウス操作は下の手順で確認する。

```bash
python3 -B tasks/poc/003/lab.py test --side B
python3 -B tasks/poc/003/lab.py test --side A
```

`launch-<side>.log` と `integration-result-<side>.json` は Windows の試験領域に出る。起動ログに更新待ちが出て結果 JSON がなければ、拡張の試験は未実行。試験ウィンドウを手動で開く場合は以下を実行する。すでに開いている場合はそのウィンドウで操作する。

```bash
python3 -B tasks/poc/003/lab.py open --side B
# B の確認後、同じ操作を A で比較する
python3 -B tasks/poc/003/lab.py open --side A
```

| 操作 | 期待する結果と確認方法 |
|---|---|
| 開いた合成フォルダーで `doc/main.tex`、続いて `doc/parts/detail.tex` を開く | 左下に WSL・Dev Container 接続名が出ず、Developer: Show Running Extensions で LaTeX Workshop がローカル。既に開いている専用ウィンドウの File → Open Folder でも同じ設定を使用できる |
| LaTeX Workshop の Build LaTeX project と View LaTeX PDF を実行 | `doc/build/main.pdf` が PDF タブに開く。LaTeX Workshop の出力では root が `doc/main.tex`、選択された recipe は WSL Docker。認証・Git 同期の要求がない |
| 子ファイルの文言を変更して保存し、続けて別の文言で保存 | PDF が最終保存の文言に更新される。別の試験フォルダーも専用ウィンドウで開き、それぞれの `build/` を確認する。出力チャネルに重複ビルドや他方の root が出ない |
| 子ファイルから SyncTeX from cursor。PDF タブで Ctrl+クリック | ソース→PDF→元のファイル・行に戻る。 `parts/other/detail.tex` と `parts/日本語 (sample).tex` でも試し、同名ファイルを区別する。再ビルド後も実施 |
| 子ファイルの本文行の先頭に `\UndefinedTask003 ` を挿入して保存 | Problems とコンパイラログにエラー。クリックした先が同じ子ファイルの2行目。失敗後は古い SyncTeX が使えず、誤りを直して保存すると診断が消え、PDF と SyncTeX が更新される |
| ビルド中に Terminate current compilation を実行 | 試験用の該当コンテナが終了し、再保存でビルドが可能。操作時間が必要なら合成プロジェクト直下の `latexmkrc` の末尾だけに `sleep 15;` を一時追加し、試験後にその行を戻す |

GUI 性能は保存、LaTeX Workshop のビルド開始・終了、PDF の更新を一つの時計で観測する。動画のフレームや拡張のイベント時刻を使い、可能なら各配置で同じ編集を予熱後20回記録する。無変更時は PDF 更新不要の結果を別に記す。この試験と CLI の性能表は別の測定である。

試験用ウィンドウを閉じた後、以下で専用領域を片付ける。共有 VS Code が起動中でも、試験用のプロセスとコンテナだけを照合する。試験用のプロセスまたはコンテナが残っている場合は削除を中断する。

```bash
python3 -B tasks/poc/003/lab.py clean
```
