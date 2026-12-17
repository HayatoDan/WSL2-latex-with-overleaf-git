# Windows 版 Codex で LaTeX を編集・ビルドする

Windows 版 ChatGPT アプリの Codex で、Windows 版 VS Code と同じ NTFS 上のフォルダーをローカルプロジェクトとして開く。指示を補足する場合は [論文用 AGENTS.md](../templates/AGENTS.md) をプロジェクトのルートへ手動で配置する。テンプレートの運用はプロジェクト単位とする。設定値や認証情報は AGENTS.md に転記しない。Codex が Windows 上で PowerShell と `wsl.exe` を利用できること、対象プロジェクトと設定を参照できることを確認する。実行環境が不明な場合やアクセスの許可が必要な場合は、ユーザーに確認する。

Task 007 の Windows 版 Codex 試験では、WSL サービスへの接続時にサンドボックス外での実行許可が必要だった。同じ制限に当たった場合は、実際に使う tool と対象フォルダーを確認し、そのビルド呼び出しについてユーザーに実行許可を求める。[Task 007 の試験結果](../tasks/reports/007_integration_test.md#利用者による-windows-版-codex-の試験)

## VS Code で実際に使う設定を特定する

1. 通常の Windows 版 VS Code を使う場合は、Codex が `Join-Path $env:APPDATA 'Code\User\settings.json'` でユーザー設定を探す。内容は JSONC として扱う。名前付きプロファイルや専用 `--user-data-dir` を使用している場合は、対象ウィンドウの **Preferences: Open User Settings (JSON)** で有効な設定を確認する。[VS Code の設定ファイル](https://code.visualstudio.com/docs/configure/settings#_settings-file-locations) · [VS Code のプロファイル](https://code.visualstudio.com/docs/configure/profiles)
2. **Preferences: Open Workspace Settings (JSON)** と対象フォルダーの設定を確認する。単一フォルダーでは `.vscode/settings.json`、保存したワークスペースでは `.code-workspace` の `settings`、複数フォルダーでは対象フォルダー固有の設定も確認する。通常はワークスペースやフォルダーがユーザー設定を上書きし、適用される言語別設定や管理ポリシーも有効値に影響する。recipe と tool の配列は、設定画面で確認した各キーの有効値を使う。[VS Code の設定と優先順位](https://code.visualstudio.com/docs/configure/settings) · [複数フォルダーの設定](https://code.visualstudio.com/docs/editing/workspaces/multi-root-workspaces)
3. LaTeX Workshop で実際に選んだ recipe を確認する。明示選択や前回の recipe を使う設定があり、常に一覧の先頭とは限らない。既に GUI でビルドした場合は **Output: LaTeX Workshop** の選択 recipe、tool、ルート文書、作業ディレクトリを照合する。ルートは子ファイルからのルート指定や読み込み関係も考慮する。[LaTeX Workshop のビルド設定](https://github.com/James-Yu/LaTeX-Workshop/wiki/Compile)

Codex は設定から、有効な recipe 名と tool の `command`、`args`、必要な場合は `env` と作業ディレクトリを取得する。通常のユーザー設定で運用する場合は、プロジェクトごとに設定ファイルの場所を伝える手順を省ける。設定を読める場合も、設定に含まれる秘密やローカルの実行値を公開ファイルや報告書に出力しない。実際のプロファイルや外部ビルド指定、複数手順や未解決の変数がある場合は、そのまま単一 tool を選ばずユーザーに確認する。

## 同じ tool を PowerShell から実行する

採用構成の単一 tool recipe では、recipe の `tools` にある名前を有効な `latex-workshop.latex.tools` から探す。各 `args` 要素を個別の引数として維持し、設定の順序で渡す。`%WORKSPACE_FOLDER%` は開いたプロジェクトフォルダー、`%DOC_EXT_W32%` はルート .tex の拡張子付きフルパスに置き換える。既存の rc が LaTeX エンジンを選ぶ。

下記の `$toolCommand` と `$configuredArgs` は、そのセッション内で有効な tool の `command` と `args` を設定した変数とする。`$projectFolder` と `$rootFile` は確認済みの Windows 絶対パスを入れる。この例には採用テンプレートの2種類のプレースホルダーだけを含む場合を示す。

```powershell
$toolArgs = @($configuredArgs | ForEach-Object {
    $_.Replace('%WORKSPACE_FOLDER%', $projectFolder).Replace('%DOC_EXT_W32%', $rootFile)
})
Push-Location -LiteralPath (Split-Path -Parent $rootFile)
try {
    & $toolCommand @toolArgs
    $buildExitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
```

終了コードと出力を確認し、失敗時は診断が示す原稿の行を修正して同じ tool で再実行する。ラッパーの出力先はルート文書の隣の `build/`。ビルド成功と PDF の更新を確認してから VS Code の PDF タブを確認する。既存 PDF が残ることがあるため、ファイルがあるだけで成功とは判断しない。

依頼例は「このフォルダーの対象ルートを確認し、VS Code で有効な LaTeX Workshop の recipe と同じ tool でビルドしてください。失敗したら該当する LaTeX のエラーを修正し、再ビルドしてください。」とする。
