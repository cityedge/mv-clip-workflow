# MV Clip Workflow

曲の音源と歌詞をもとにコンテを作り、カットごとの画像を用意し、Google ColabのLTX 2.3または2.5で編集用MP4を生成します。素材整理アプリ **MV Clip Prep** が利用者の入口です。完成したクリップと元の音源を、別製品のMV Clip Studio Webへ渡して編集します。

## 使い始める

PC版ChromeまたはEdgeで素材整理アプリを開いてください。右上の「利用ガイド・ダウンロード」から初回手順、企画プラグイン、CPU・GPUノートブックに進めます。<a href="https://cityedge.github.io/mv-clip-workflow/" target="_blank" rel="noopener noreferrer">MV Clip Prep を開く / Open app</a> · <a href="https://cityedge.github.io/mv-clip-workflow/manual.html" target="_blank" rel="noopener noreferrer">利用ガイド / User guide</a>

ローカルで使う場合は、リポジトリのZIPを展開し、`docs/index.html` を開いてください。

For offline use, extract the repository and open `docs/index.html` in desktop Chrome or Edge. On the hosted site, open **User guide & downloads** for the English guide, planning plugin and the CPU/GPU pairs for 2.3 and 2.5. The CPU notebook prepares models in Drive. The GPU notebook creates MP4 clips for your editor.

## 配布と更新

- 素材の配置例、2種類のJSONの仕様、CPU・GPUノートブックの処理、生成物と下書きの保存先は技術ノートにあります。[技術ノート / Technical notes](TECHNICAL_NOTES.md)
- 公開版ごとの変更点と配布ZIPは変更履歴から確認できます。[変更履歴 / Changelog](CHANGELOG.md)
- `docs/` はそのまま配信できる静的サイト。各ノートブックは実行コードを内包し、モデルは利用者のDriveに保存します。作品や認証情報をリポジトリに追加する必要はありません。
- `src/` はこのパッケージのビルド用ソースです。通常版Colabや編集アプリのリポジトリをチェックアウトする作業は不要です。
- 開発者はPython 3.10以降とPyYAMLを用意し、ルートで `python -B src/tools/ltx25_mv_colab/build.py --refresh-pages` を実行します。`docs/` と `output/mv-clip-workflow/` の配布ZIPが更新されます。企画スキルが出力JSONを検査する実行環境には `jsonschema>=4.18` も必要です。
- GitHubで公開するときは Settings → Pages → **Deploy from a branch** で `main` と `/docs` を選びます。<a href="https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site" target="_blank" rel="noopener noreferrer">GitHub Pagesの公開元設定</a>

ソフトウェアの配布条件は[LICENSE](LICENSE)にあります。モデルの利用条件はCPUノートブックに記載の配布元で確認してください。

## v0.6.0 の高速読み込み / Fast model loading

02（LTX-2.5）と04（LTX-2.3）の①で高速読み込みが標準になりました。Drive接続後、同じアカウントで追加認証すると、環境構築と並行してモデルを一時ディスクに転送します。認証や転送ができない場合は、準備できた組を残して他のモデルをDriveから読み込みます。オフにすると追加認証はありません。v0.5.0でモデルを準備済みならGPU版だけを新しいランタイムで開いてください。

Fast loading is enabled by default in GPU notebooks 02 and 04. Authorize the same account after mounting Drive. Colab copies models to temporary disk during setup and reads any incomplete groups from Drive. Uncheck the option to skip the extra authorization. With models already prepared in v0.5.0, open the updated GPU notebook in a fresh runtime.

## 生成方式 / Generation methods

カットを適用してから「生成方式」を選びます。標準の8＋3は縦横を半分にして8ステップ、拡大後に3ステップ実行します。フル8（F8）は最終解像度で8ステップを1回実行します。時間がかかるため、まず短いカットで試してください。

方式を変えると適用中のカットの下書きが保存され、両モデルで共有されます。未設定のカットと「元の設定をロード」は8＋3です。バッチでも各カットの方式を使います。生成済みのカットを比較するときは同じ数値のSeedを指定し、方式を切り替えて「MVクリップを生成」を押します。F8のMP4にはモデル名の直後に `_F8_` が入ります。

Apply a cut, then choose a generation method. Standard 8 + 3 runs eight steps at half width and height, upscales, then runs three more steps. Full 8 (F8) runs eight steps at output resolution. It takes longer, so try a short clip first.

Changing the method saves the applied cut’s draft for both models. Batches use each cut’s method. Unset cuts and Load original settings use 8 + 3. To compare takes, use a fixed seed, switch methods and press Generate MV clip for each take. F8 filenames include `_F8_` after the model.

## プレビューと連続生成 / Preview and batch generation

Prepで素材を照合したら、移動ボタン直前の「本編プレビュー」で曲に合わせて静止画を再生・シークできます。Colabではまず1本生成して演出を確認し、次に開始したいカットを選んで「未生成を5件／10件／全件」を押します。「このカットが終わったら停止」で、現在のMP4を保存して区切れます。

Preview the timed storyboard with the shared song before moving media. In Colab, try a single take, then select the starting cut and generate up to 5, 10 or all remaining ready cuts. Keep the form open. Stop after current cut lets the current MP4 finish saving.

「末尾まで進んだら先頭に戻って未生成を探す」をオンにすると、選択位置より前も一度だけ確認します。既定はオフで、5件・10件の上限は折り返し前後の合計です。

Enable batch wraparound to include earlier cuts once. The option defaults to off. The batch limit applies across both parts of the list.
