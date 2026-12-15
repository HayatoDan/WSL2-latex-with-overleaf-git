# Task 002 の再現手順

開発用 worktree のルートから、普段の WSL ユーザーで実行する。Bash、Python 3（試験用）、WSL 内の Docker CLI とそのローカル Engine、取得済みの TeX Live が必要。PDF のテキスト検査にはイメージ内の Ghostscript を使う。Windows 経由の試験には WSL Interop、`wsl.exe` と Windows PowerShell を使う。

```bash
python3 tasks/poc/002/check.py --windows --samples 20
```

`--windows` を省くと WSL 内の試験だけになる。`--samples 0` は計測を省く。イメージを指定しない場合は、ローカルの `texlive/texlive:latest` に対応する RepoDigest が一意に見つかったときに、その固定参照で全試験を実行する。取得済みの別の版を指定するには `--image 'texlive/texlive@sha256:<digest>'` を使う。山括弧内はこの環境で取得済みの digest に置き換える。

試験は合成文書と既存の公開 `latexmkrc` テンプレートを `projects/astex-next-task002/` の一時ディレクトリにコピーする。この領域はリポジトリの除外規則に含まれる。PDF、ログ、計測対象ファイルは実行中だけこの領域に置く。成功・失敗を問わず Python の一時ディレクトリを片付ける。コンテナの識別子は実行ごとの一時ファイルに記録し、中断試験では対象コンテナを個別に照合する。

`bash tasks/poc/002/build.sh <image> <absolute-root.tex>` が試験用の直接入口。ルート文書の親をプロジェクトとして扱い、既存の `build/` を必要とする。mount 先は `/work`。試験以外では利用せず、既存論文や未確認の rc を渡さない。起動時のイメージ取得、VS Code 設定、SyncTeX ファイルの書き換えは行わない。

変更なしの試験は PDF の更新時刻と latexmk の出力を照合する。文献・索引・子文書は生成 PDF のテキストを検査する。性能測定の p95 は nearest rank を使う。機能試験の単発計測と、予熱後の繰り返し計測は別に出力される。
