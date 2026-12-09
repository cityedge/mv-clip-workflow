# MV Clip Workflow

曲の音源と歌詞をもとにコンテを作り、カットごとの画像を用意し、Google ColabのLTX 2.5で編集用MP4を生成します。素材整理アプリ **MV Clip Prep** が利用者の入口です。完成したクリップと元の音源を、別製品のMV Clip Studio Webへ渡して編集します。

## 使い始める

GitHub Pagesを公開した場合は、そのトップページで素材整理アプリが開きます。ローカルではリポジトリのZIPを展開し、PC版ChromeまたはEdgeで `docs/index.html` を開いてください。アプリ右上の「利用ガイド・ダウンロード」から初回手順、企画プラグイン、CPU・GPUノートブックに進めます。[利用ガイドのファイル](docs/manual.html)

For offline use, extract the repository and open `docs/index.html` in desktop Chrome or Edge. On the hosted site, open **User guide & downloads** for the English guide, planning plugin and both notebooks. The CPU notebook prepares models in Drive. The GPU notebook creates MP4 clips for your editor.

## 配布と更新

- `docs/` はそのまま配信できる静的サイト。各ノートブックは実行コードを内包し、モデルは利用者のDriveに保存します。作品や認証情報をリポジトリに追加する必要はありません。
- `src/` はこのパッケージのビルド用ソースです。通常版Colabや編集アプリのリポジトリをチェックアウトする作業は不要です。
- 開発者はPython 3.10以降とPyYAMLを用意し、ルートで `python -B src/tools/ltx25_mv_colab/build.py --refresh-pages` を実行します。`docs/` と `output/mv-clip-workflow/` の配布ZIPが更新されます。企画スキルが出力JSONを検査する実行環境には `jsonschema>=4.18` も必要です。
- GitHubで公開するときは Settings → Pages → **Deploy from a branch** で `main` と `/docs` を選びます。相対リンクを使っているので、リポジトリ名や公開URLの埋め込みは不要です。<a href="https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site" target="_blank" rel="noopener noreferrer">GitHub Pagesの公開元設定</a>

ソフトウェアの配布条件は[LICENSE](LICENSE)にあります。モデルの利用条件はCPUノートブックに記載の配布元で確認してください。
