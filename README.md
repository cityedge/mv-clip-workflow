# MV Clip Workflow v1.2.1

音源と歌詞からMVのカットを企画し、人物参照を使ってクリップを生成します。Google ColabとWindows版Generatorで同じ作品フォルダーを使えます。

**[MV Clip Prep を開く](https://cityedge.github.io/mv-clip-workflow/)**　・　[利用ガイドとダウンロード](https://cityedge.github.io/mv-clip-workflow/manual.html)　・　[English guide](https://cityedge.github.io/mv-clip-workflow/manual.html#en)

## ダウンロード

| ファイル | 内容 |
| --- | --- |
| [標準セット ZIP](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.2.1/MV_Clip_Workflow_v1.2.1.zip) | 企画・画像生成・字幕の3スキル、Prep、ColabのCPU・GPUノートブック、日英ガイド、企画例 |
| [Windows版 Generator ZIP](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.2.1/MV_Clip_Generator_Local_Windows_v1.2.1.zip) | ローカル生成用のアプリと導入資料。Python、NVIDIA GPU、ComfyUI v0.37.0以上が必要です。企画とPrepには標準セットを使います。 |

どちらもモデルと制作素材は別途用意します。[リリースとSHA-256](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.2.1) · [旧版 v0.7.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.7.0)

## v1.2.1 の主な変更

- Colabで動画生成中にComfyUIが状況確認に応答しなくなると、ComfyUIを再起動し、同じ設定とSeedで最大1回再試行します。成功すればバッチを続行します。
- 応答待ち時間の初期値は30秒です。状況確認に応答があれば、時間のかかる生成も続行します。Windows版では外部のComfyUIを自動再起動しません。
- 作品標準が未設定で両方のエンジンが使える場合は、LTX 2.3で開きます。既存作品の再生成前には「作品標準」を確認してください。

v1.2.0の作品とモデルを引き続き使えます。Colabでは02を差し替え、新しいランタイムで①から実行してください。Windowsでは新版を別フォルダーに展開してください。[変更履歴と更新時の注意](CHANGELOG.md)

## 最初のクリップを作る

1. 標準セットを展開し、`manual.html` を開きます。音源、セクション付き歌詞、SRTから企画を作り、開始画像や人物参照を用意します。
2. PC版ChromeまたはEdgeでPrepを開き、音源と画像を確認します。選択した素材を作品フォルダーに移動するので、元の配置を残す場合はコピーを使ってください。
3. Colabでは01でモデルを準備し、作品フォルダー全体を `マイドライブ/LTX25_Colab/` に置き、02で生成します。Windows版では `README_JA_EN.md` に沿って準備し、同じ作品をPCで直接開きます。
4. 単体・全編プレビューで比較し、必要なカットを再生成します。顔補修やFHD・WQHDへのアップスケールも選べます。

[MV Clip Studio Web](https://cityedge.github.io/mv-clip-studio-web/) は、作ったクリップと音源を曲に合わせて並べてMVに仕上げる別のブラウザーアプリです。リンク先から編集用のマニュアルを開けます。

## English

Download the standard ZIP and open `manual.html`. Plan the shots, prepare images and timed lyrics, then check the project in Prep using desktop Chrome or Edge. Prep moves selected files. Use copies to preserve the originals. Run 01 on CPU to prepare models and 02 on GPU to generate clips, or use the separate Windows generator with your local ComfyUI installation.

## 開発と配布

- [変更履歴](CHANGELOG.md) · [技術ノートとビルド方法](TECHNICAL_NOTES.md) · [ライセンス](LICENSE)
- 利用するモデル、サービス、素材の条件と生成物の利用範囲はご自身で確認してください。
