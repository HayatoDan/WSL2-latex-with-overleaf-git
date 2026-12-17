# オフライン執筆と復旧

Windows NTFS 上のプロジェクトを Windows 版 VS Code で開く。LaTeX Workshop がソース保存時に WSL2 上の Docker Engine を呼び出す。Git for Windows でのリモート同期は別操作とする。

## 接続があるときの準備

1. Windows 版 VS Code、LaTeX Workshop、Git for Windows、WSL2 のディストリビューション、Docker Engine と Python 3 を準備する。Windows 版 VS Code と LaTeX Workshop は、出先に向かう前に起動し、必要な拡張がロードされることを確認する。セットアップや更新に使うインストーラー・VSIX が必要なら、対応する版を事前に保管する。
2. Docker Engine にテスト済みの TeX Live イメージを用意する。プロジェクトの `latexmkrc`、フォント、画像、参考文献など、ビルドに要る素材もローカルにそろえる。
3. [LaTeX Workshop のユーザー設定例](../templates/vscode/latex-workshop.json) に WSL のディストリビューション名、ビルドラッパーの WSL 側パス、取得済みイメージの固定参照を入れる。通常は `texlive/texlive@sha256:<registry-digest>` を使う。オフラインの間に自動更新や自動フェッチを止める運用では、次の設定を同じユーザー設定へ追加する。VS Code 1.125 より前の版では、拡張機能の自動更新には `false` を使う。更新は接続が安定している執筆時間外に計画する。[VS Code の更新設定](https://code.visualstudio.com/docs/supporting/faq#_how-do-i-opt-out-of-vs-code-autoupdates) · [拡張機能の更新設定](https://code.visualstudio.com/docs/configure/extensions/extension-marketplace)

```json
{
    "update.mode": "none",
    "extensions.autoCheckUpdates": false,
    "extensions.autoUpdate": "off",
    "git.autofetch": false
}
```

設定は今後の自動更新を抑止する。共有インストールですでに更新処理が進行中なら、通常の更新が完了してから使う。Task 003 では専用プロファイルからの起動も共有インストールの更新ロックにより待たされた。

## 編集・コミット・再接続

ネットワーク不調時も、Windows 上のファイルを開き、普段どおり保存する。リモートの認証や通信に失敗した場合は同期を切り上げ、Git for Windows の `git status`、`git add -- <files>`、`git commit` で変更を手元に記録する。既存の PDF が残っている場合は閲覧できる。新しい保存内容が反映されたかはビルド結果で判断する。

再接続後は作業ブランチで `git fetch origin` を実行し、`git status -sb` で upstream との差を確認する。リモートから先に進んだ履歴を取り込む必要がある場合は `git merge --ff-only '@{upstream}'` を使う。履歴が分岐していればプロジェクトの既存の運用に従って解消する。ローカルのコミットを確認してから `git push` する。認証操作は必要になった時点で行う。[git-fetch](https://git-scm.com/docs/git-fetch) · [git-merge](https://git-scm.com/docs/git-merge) · [git-push](https://git-scm.com/docs/git-push)

## WSL2 と Docker の復旧

1. Windows の PowerShell で `wsl --list --verbose` を実行して対象を確認し、`wsl --distribution <distribution>` で起動する。これは導入済みのディストリビューションを使う手順である。[WSL の基本コマンド](https://learn.microsoft.com/windows/wsl/basic-commands)
2. WSL 内で一般ユーザーとして `docker --host unix:///var/run/docker.sock info` が通るか確認する。停止していて、対象の Engine を既存の systemd サービスとして管理している場合は `sudo systemctl start docker` で起動し直す。別のサービス管理方式で導入した場合は既存の起動方法を使う。権限エラーの場合は、そのユーザーの既存のソケットアクセスを確認する。[Docker Engine の起動](https://docs.docker.com/engine/daemon/start/) · [WSL の systemd](https://learn.microsoft.com/windows/wsl/systemd)
3. `docker image inspect '<固定参照>'` が通るか確認する。Engine が応答しなければラッパーは Engine 不達を表示し、Engine が応答して固定参照が見つからなければイメージ欠落を表示する。イメージがなければアーカイブから復元する。
4. VS Code で再保存するか **Build LaTeX project** を実行し、LaTeX Workshop の出力と PDF を確認する。

## TeX Live のバックアップ

WSL で、既存タグが採用した固定参照と同じイメージを指すことを確認してから、アーカイブと照合情報を作る。以下の `<registry-digest>` と `<existing-tag>` は実際の値に置き換える。`RepoDigest` は配布元のマニフェストまたはインデックスの参照で、`.Id` は現在のローカルストアが示すイメージ ID である。両方を記録する。アーカイブ、チェックサム、照合情報はワークツリー外のバックアップ先に保管する。[docker image save](https://docs.docker.com/reference/cli/docker/image/save/) · [Docker のイメージダイジェスト](https://docs.docker.com/dhi/core-concepts/digests/)

```bash
pin='texlive/texlive@sha256:<registry-digest>'
tag='texlive/texlive:<existing-tag>'
(
    set -eu
    engine=(docker --host unix:///var/run/docker.sock)
    id=$("${engine[@]}" image inspect --format '{{.Id}}' "$pin")
    test "$id" = "$("${engine[@]}" image inspect --format '{{.Id}}' "$tag")"
    printf '%s\n' "$pin" "$tag" "$id" > texlive-reference.txt
    "${engine[@]}" image inspect --format '{{.Os}}/{{.Architecture}}' "$tag" >> texlive-reference.txt
    "${engine[@]}" image save --output texlive.tar "$tag"
    sha256sum texlive.tar > texlive.tar.sha256
)
```

復元先のプラットフォームと Docker のストア形式を確認する。タグが競合する作業環境では、まず独立した Docker ストアで復元結果を確認する。`sha256sum -c texlive.tar.sha256` が成功したら `docker image load --input texlive.tar` を実行する。復元後、固定参照が解決できて記録した ID とプラットフォームを照合できれば、元の設定を使う。

ストアやアーカイブによっては、内容が復元されても元のリポジトリダイジェストが名前として解決できない。その場合は復元したタグの `.Id` とプラットフォームを記録と比較する。**両方が一致したときだけ** LaTeX Workshop のイメージ引数に完全な `sha256:<local-image-id>` を設定し、その ID でローカルのビルドを確認する。照合できない場合は、対応するストアで復元を確認するか、接続回復後に元の固定参照を再取得する。[docker image load](https://docs.docker.com/reference/cli/docker/image/load/) · [Docker のイメージストア](https://docs.docker.com/engine/storage/containerd/)

## TeX Live のキャッシュ

開発版ラッパーは、全エンジンで `TEXMFVAR` と `TEXMFCACHE` を同じ `/texlive-cache` に向ける。このディレクトリだけを WSL の Linux ファイルシステムに保存する。既定の保存先は `~/.cache/astex/texlive-v1/<image-id>/<project-key>/`。WSL 側で `XDG_CACHE_HOME` を指定した場合は、その下の `astex/texlive-v1/` を使う。相対パスや Windows／ネットワーク側のファイルシステムへの設定はエラーになる。HOME と TeX の設定ファイル領域はコンテナの一時領域を使う。[TeX Live のキャッシュ変数](https://texdoc.org/serve/texlive/1)

キャッシュは Docker が返す完全なイメージ ID と、開いているプロジェクトの絶対パスから得たキーで分ける。イメージを切り替えると別領域を使い、旧イメージへ戻す場合はその領域を再利用する。異なるプロジェクトは領域を共有せず、同じプロジェクトのビルドは既存の排他処理で直列に扱う。通常のフォント・ソースの変更時は TeX Live 側の更新判定を使う。

キャッシュは再生成可能なデータなのでバックアップの必須対象には含めない。問題が発生したときは、そのプロジェクトのビルドを終了し、対応するプロジェクトキーのディレクトリだけを退避して再ビルドする。新しいラッパーやプロジェクト移動後の初回には、キャッシュ作成時間がかかる。不要になった旧イメージや旧プロジェクトのキャッシュは、使われていないことを確認して個別に片付ける。
