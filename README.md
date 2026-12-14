# MV Clip Workflow

曲の音源と歌詞をもとにコンテを作り、カットごとの画像を用意し、Google ColabのLTX 2.3または2.5で編集用MP4を生成します。素材整理アプリ **MV Clip Prep** が利用者の入口です。完成したクリップと元の音源を、別製品のMV Clip Studio Webへ渡して編集します。

## 使い始める

PC版ChromeまたはEdgeで素材整理アプリを開いてください。右上の「利用ガイド・ダウンロード」から初回手順、企画プラグイン、CPU・GPUノートブックに進めます。<a href="https://cityedge.github.io/mv-clip-workflow/" target="_blank" rel="noopener noreferrer">MV Clip Prep を開く / Open app</a> · <a href="https://cityedge.github.io/mv-clip-workflow/manual.html" target="_blank" rel="noopener noreferrer">利用ガイド / User guide</a>

ローカルで使う場合は、リポジトリのZIPを展開し、`docs/index.html` を開いてください。

For offline use, extract the repository and open `docs/index.html` in desktop Chrome or Edge. On the hosted site, open **User guide & downloads** for the English guide, planning plugin and the five notebooks for 2.3, 2.5 and dual use. The CPU notebook prepares models in Drive. The GPU notebook creates MP4 clips for your editor.

<a href="https://github.com/cityedge/mv-clip-workflow/releases/download/v0.7.0/MV_Clip_Workflow_v0.7.0.zip" target="_blank" rel="noopener noreferrer">v0.7.0 パッケージ一式 / Download ZIP</a>

## v0.7.0 · ノートブックの選び方 / Choose your notebooks

| 使い方 / Workflow | 初回のモデル準備 / CPU | 生成 / GPU |
| --- | --- | --- |
| LTX 2.5 | 01 | 02 |
| LTX 2.3 | 03 | 04 |
| カットごとに切り替え / Both models | 01 ＋ 03 | 05 |

**05を使う場合**　01と03を同じDriveで順番に実行し、`05_Generate_Clips_GPU_Dual.ipynb` を開きます。両モデルを準備済みなら05から始められます。作品の再アップロードは不要です。高速読み込みは両方で約80.4 GB、単独で約40～41 GBを一時ディスクに転送し、別途12 GiBの作業用空きを確保します。追加認証を見送った場合や転送できなかった組はDriveから直接読み込みます。

05の標準エンジンは初期値が2.5です。特定のカットだけ2.3で試すには、カットを適用し、横線の下で2.3を指定します。「標準に従う」なら生成時の作品標準を使います。エンジンが変わると生成前にComfyUIを再起動します。バッチはカット順です。別のノートブックへ移るときは、保存確定後にランタイムを削除してください。

**For 05**, run 01 and 03 on the same Drive first. Reuse existing models and projects. Fast loading stages about 80.4 GB for both models or 40–41 GB for one, plus a 12 GiB reserve. Unavailable groups use Drive directly. Set the project engine (initially 2.5), then apply a cut and choose a fixed engine or “Use default” below the divider. Switching engines restarts ComfyUI at generation time. Batches keep cut order. Finish saving and delete the runtime before changing notebooks.

「未ロード」は選択したカットがまだ未適用という意味です。単発生成は適用中の設定、バッチは選択位置を使います。プレビュー中の「読み込みを中止」は動画生成に影響しません。

“Not loaded” means the selected cut has not been applied. Single generation uses the applied settings. Batches start at the dropdown selection. Cancel loading stops only the preview.

## 配布と更新

- 素材の配置例、2種類のJSONの仕様、CPU・GPUノートブックの処理、生成物と下書きの保存先は技術ノートにあります。[技術ノート / Technical notes](TECHNICAL_NOTES.md)
- 公開版ごとの変更点と配布ZIPは変更履歴から確認できます。[変更履歴 / Changelog](CHANGELOG.md)
- `docs/` はそのまま配信できる静的サイト。各ノートブックは実行コードを内包し、モデルは利用者のDriveに保存します。作品や認証情報をリポジトリに追加する必要はありません。
- `src/` はこのパッケージのビルド用ソースです。通常版Colabや編集アプリのリポジトリをチェックアウトする作業は不要です。
- 開発者はPython 3.10以降とPyYAMLを用意し、ルートで `python -B src/tools/ltx25_mv_colab/build.py --refresh-pages` を実行します。`docs/` と `output/mv-clip-workflow/` の配布ZIPが更新されます。企画スキルが出力JSONを検査する実行環境には `jsonschema>=4.18` も必要です。
- GitHubで公開するときは Settings → Pages → **Deploy from a branch** で `main` と `/docs` を選びます。<a href="https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site" target="_blank" rel="noopener noreferrer">GitHub Pagesの公開元設定</a>

ソフトウェアの配布条件は[LICENSE](LICENSE)にあります。モデルの利用条件はCPUノートブックに記載の配布元で確認してください。

## 生成方式 / Generation methods

上段の「作品の標準生成方式」は初期値が8＋3です。下段の「このカットの生成方式」で「標準に従う」、8＋3、フル8を選びます。明示した方式は作品の標準を変えても固定されます。8＋3は縦横を半分にして8ステップ、拡大後に3ステップ実行します。フル8（F8）は最終解像度で8ステップを1回実行します。時間がかかるため、まず短いカットで試してください。

方式を変えると適用中のカットの下書きが保存され、両モデルで共有されます。未設定と「元の設定をロード」は作品の標準に従います。旧版の下書きでは8＋3を標準に従う設定、フル8を個別指定として扱います。バッチでも各カットの方式を使います。生成済みのカットを比較するときは同じ数値のSeedを指定し、方式を切り替えて「MVクリップを生成」を押します。F8のMP4にはモデル名の直後に `_F8_` が入ります。

Set the project default method above (initially 8 + 3). Below, choose Use default, 8 + 3 or Full 8 for the applied cut. Explicit choices stay fixed when the default changes. 8 + 3 runs eight steps at half width and height, upscales, then runs three more steps. Full 8 (F8) runs eight steps at output resolution. It takes longer, so try a short clip first.

Changing the method saves the applied cut’s draft for both models. Batches use each cut’s method. Unset cuts and Load original settings follow the project default. Legacy 8 + 3 drafts inherit the default. Legacy Full 8 drafts stay fixed. To compare takes, use a fixed seed, switch methods and press Generate MV clip for each take. F8 filenames include `_F8_` after the model.

## プレビューと連続生成 / Preview and batch generation

GPUフォーム上段の「生成済みクリップをプレビュー」で、選択作品の `renders/` を確認できます。全テイクから1本を選ぶか、本編の最新テイクを順に再生します。生成中は先読みを休止します。新しいテイクは「動画一覧を更新」で反映します。

Open “Preview rendered clips” in the GPU form to play any MP4 in the selected project's `renders/` folder or watch the latest take of each main cut in sequence. Prefetch pauses during generation. Refresh videos to include new takes.

Prepで素材を照合したら、移動ボタン直前の「本編プレビュー」で曲に合わせて静止画を再生・シークできます。Colabではまず1本生成して演出を確認し、次に開始したいカットを選んで「未生成を5件／10件／全件」を押します。「このカットが終わったら停止」で、現在のMP4を保存して区切れます。

Preview the timed storyboard with the shared song before moving media. In Colab, try a single take, then select the starting cut and generate up to 5, 10 or all remaining ready cuts. Keep the form open. Stop after current cut lets the current MP4 finish saving.

「末尾で先頭に戻る」をオンにすると、選択位置より前も一度だけ確認します。「生成済みも再生成」をオンにすると、生成済みのカットも含めて新しいテイクを保存します。既存のMP4は残ります。両方オンでも各カットは1回までです。作品を変えると再生成はオフに戻ります。どちらも既定はオフで、5件・10件の上限は折り返し前後の合計です。

Enable “Wrap to start” to include earlier cuts once. “Regenerate completed cuts” includes existing takes and saves new MP4s without overwriting previous files. Each ready cut runs at most once per batch. Both options default to off. Changing projects resets regeneration. The batch limit applies across both parts of the list.
