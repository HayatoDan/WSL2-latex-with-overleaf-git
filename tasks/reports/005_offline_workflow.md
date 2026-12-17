# Task 005 — Offline Workflow

**Done。** 通信失敗を模擬した Windows 版 VS Code で起動・保存・ビルドを確認し、Git とバックエンドの復旧を [オフライン運用手順](../../docs/offline-workflow.md) にまとめた。

| 項目 | 確認結果 |
|---|---|
| Windows 版 VS Code と拡張 | 専用プロファイルで VS Code 1.151.0 と LaTeX Workshop 10.20.1 を起動。Chromium の接続を応答しないループバックのプロキシに向け、更新抑止設定の適用、ファイルの編集・保存、固定 RepoDigest での PDF 再生成を確認した。完全な Windows 回線断や、進行中の共有インストールの更新は未試験。現行版の `extensions.autoUpdate` は `"off"` を使う。[VS Code 1.125 の設定変更](https://code.visualstudio.com/updates/v1_125) |
| Git for Windows | 到達不能なプロキシ経由の fetch 失敗と、Windows のループバック上の HTTP 401 を別々に再現した。認証情報は使わず、試験用のプロンプトを無効にした。独立リポジトリでローカルコミットし、接続先を試験用の bare リポジトリに切り替えて push できた。接続不能なリモート URL を持つ状態で VS Code の保存ビルドも成功した。実リモートの認証と同期は未試験。 |
| WSL2 と Docker Engine | Windows から既に稼働している WSL2 を呼び出し、ループバックのみの WSL ネットワーク名前空間から Docker の Unix ソケットに到達した。WSL2 の停止状態からの起動と共有 Docker サービスの停止・再起動は未試験。ビルドコンテナの `--network none` は Task 004 の確認結果を引き継いだ。 |
| Engine 不達・イメージ欠落と復帰 | 試験用の存在しない Unix ソケットをラッパーに渡すと Engine 不達を表示し、稼働中の Engine に未取得ダイジェストを指定するとローカルのイメージ欠落を表示した。有効な完全イメージ ID へ戻すと PDF が生成され、別試行では VS Code の固定 RepoDigest による保存ビルドも成功した。 |
| TeX Live のバックアップと復元 | 取得済みイメージからタグ付き・ダイジェスト指定の2種類のアーカイブをエクスポートし、ネットワークを分離した専用 containerd に展開なしでインポートした。タグ付きアーカイブにはタグと元のダイジェストが含まれ、復元ストアから読み取ったマニフェストまたはインデックスをハッシュして元の値と照合した。ダイジェスト指定のアーカイブでは内容のダイジェストを保持し、タグは含まれなかった。 |

専用 Docker Engine は非特権ユーザー名前空間で起動時に終了した。空の Docker ストアへの `docker image load` と、復元した Docker イメージでのコンパイルは未確認。試験済みの復元は専用 containerd ストアへの内容のインポートと照合である。バックアップ手順は元の RepoDigest とイメージ ID、プラットフォームを保存し、Docker で復元した後に照合するようにした。RepoDigest が解決できない場合は、照合済みの完全イメージ ID を使えるようにした。[docker image save](https://docs.docker.com/reference/cli/docker/image/save/) · [docker image load](https://docs.docker.com/reference/cli/docker/image/load/)

ラッパーには、不達・応答タイムアウトとイメージ欠落の診断、および完全なローカルイメージ ID の受付を追加した。単体試験は既存分を含む21件が成功した。Task 003・004 の性能測定とエンジン全組合せの試験は再実施していない。共有 Engine、既存の論文、共有 VS Code 設定とホストのネットワーク設定は変更していない。

未検証事項と再試験の条件は [Task 007 の引継ぎ](../007_integration_test.md) に記録した。
