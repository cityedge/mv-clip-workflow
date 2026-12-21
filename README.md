# MV Clip Workflow v1.4.0

音源と歌詞からMVのカットを企画し、人物参照を使ってクリップを生成します。Google ColabとWindows版Generatorで同じ作品フォルダーを使えます。

**[MV Clip Prep を開く](https://cityedge.github.io/mv-clip-workflow/)**　・　[利用ガイドとダウンロード](https://cityedge.github.io/mv-clip-workflow/manual.html)　・　[English guide](https://cityedge.github.io/mv-clip-workflow/manual.html#en)

## ダウンロード

| ファイル | 内容 |
| --- | --- |
| [標準セット ZIP](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.4.0/MV_Clip_Workflow_v1.4.0.zip) | 企画・画像生成・字幕の3スキル、Prep、ColabのCPU・GPUノートブック、日英ガイド、企画例 |
| [Windows版 Generator ZIP](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.4.0/MV_Clip_Generator_Local_Windows_v1.4.0.zip) | ローカル生成用のアプリと導入資料。Python、NVIDIA GPU、ComfyUI v0.37.0以上が必要です。企画とPrepには標準セットを使います。 |

どちらもモデルと制作素材は別途用意します。[リリースとSHA-256](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.4.0) · [旧版 v0.7.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.7.0)

## v1.4.0 の主な変更

- **アップスケールにLiveActionSR Qualityを追加**　色面を滑らかに仕上げたい場合やセルアニメ調の映像にはLiveActionSR（FHD・720p）、細かな質感を残したい場合には従来のEfRLFN（FHD・WQHD）を試せます。両方あるときの初期値はLiveActionSRのFHDです。同じテイクを両方で処理しても、出力と履歴は別々に残ります。
- **歌唱ガイドに「音源参照なし」を追加**　曲の区間と原曲の試聴を保ち、生成モデルに音を渡さずに映像を作ります。保存するMP4には原曲が入ります。無音のクリップには「音源なし」を使います。
- **Windows版の「アプリの終了」**　接続欄の右上からGeneratorのローカルサーバーを停止できます。接続中はGPUメモリを解放するか選べます。ComfyUIは起動したままです。終了表示を確認してタブを閉じてください。

### v1.3.0 から更新する場合

- **Colab**　新版の01を同じDriveに接続します。ボーカル分離とEfRLFNが配置済みなら、追加で自動選択されるのはLiveActionSR Quality（約192 KB）だけです。「選択分を取得」→「保存を確定して終了」と進み、新版の02を起動します。既存のLTXの再取得や再認証は不要です。
- **Windows**　新しいフォルダーに展開し、既存の環境とモデルを指定します。LiveActionSRを使う場合は `MODEL_LIST.md` のリンクから `quality.safetensors` を取得し、アプリの `models/upscale_models/` に置きます。
- **既存作品**　EfRLFNだけでも引き続き使えます。従来の `upscaled/FHD/` と `upscaled/WQHD/` はそのままです。LiveActionSRは `upscaled/FHD2/` と `upscaled/720P/` に保存し、ファイル名に `UP_FHD2` と `UP_720P` が付きます。 [変更履歴](CHANGELOG.md)

## 最初のクリップを作る

1. 標準セットを展開し、`manual.html` を開きます。音源、セクション付き歌詞、SRTから企画を作り、開始画像や人物参照を用意します。
2. PC版ChromeまたはEdgeでPrepを開き、音源と画像を確認します。選択した素材を作品フォルダーに移動するので、元の配置を残す場合はコピーを使ってください。
3. Colabでは01でモデルを準備し、作品フォルダー全体を `マイドライブ/LTX25_Colab/` に置き、02で生成します。Windows版では `README_JA_EN.md` に沿って準備し、同じ作品をPCで直接開きます。
4. 単体・全編プレビューで比較し、必要なカットを再生成します。顔補修や720p・FHD・WQHDへのアップスケールも選べます。

[MV Clip Studio Web](https://cityedge.github.io/mv-clip-studio-web/) は、作ったクリップと音源を曲に合わせて並べてMVに仕上げる別のブラウザーアプリです。リンク先から編集用のマニュアルを開けます。

## English

Download the standard ZIP and open `manual.html`. Plan the shots, prepare images and timed lyrics, then check the project in Prep using desktop Chrome or Edge. Prep moves selected files. Use copies to preserve the originals. Run 01 on CPU to prepare models and 02 on GPU to generate clips, or use the separate Windows generator with your local ComfyUI installation.

See the [v1.4.0 changes and upgrade steps](CHANGELOG.md#english) for LiveActionSR Quality, No audio guide and Exit app on Windows.

## 開発と配布

- [変更履歴](CHANGELOG.md) · [技術ノートとビルド方法](TECHNICAL_NOTES.md) · [ライセンス](LICENSE)
- 利用するモデル、サービス、素材の条件と生成物の利用範囲はご自身で確認してください。
