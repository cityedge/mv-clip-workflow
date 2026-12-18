# MV Clip Workflow v1.1.0

音源と歌詞からMVのカットを企画し、人物参照を使ってクリップを生成します。Google ColabとWindows版Generatorで同じ作品フォルダーを使えます。

**[MV Clip Prep を開く](https://cityedge.github.io/mv-clip-workflow/)**　・　[利用ガイドとダウンロード](https://cityedge.github.io/mv-clip-workflow/manual.html)　・　[English guide](https://cityedge.github.io/mv-clip-workflow/manual.html#en)

## ダウンロード

| ファイル | 内容 |
| --- | --- |
| [標準セット ZIP](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.1.0/MV_Clip_Workflow_v1.1.0.zip) | 企画・画像生成・字幕の3スキル、Prep、ColabのCPU・GPUノートブック、日英ガイド、企画例 |
| [Windows版 Generator ZIP](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.1.0/MV_Clip_Generator_Local_Windows_v1.1.0.zip) | ローカル生成用のアプリと導入資料。Python、NVIDIA GPU、ComfyUI v0.37.0以上が必要です。企画とPrepには標準セットを使います。 |

どちらもモデルと制作素材は別途用意します。[リリースとSHA-256](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.1.0) · [旧版 v0.7.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.7.0)

## v1.1.0 でできるようになったこと

「静止画」で作品内の画像を確認し、「1カット」で開始・終了画像を差し替えられます。スナップショットを人物参照や顔補修にも使えます。プレビューの「生成時の設定」でテイクごとの記録を確認できます。Windows版ではComfyUIのログも確認できます。

v1.0.0の作品とモデルを引き続き使えます。Colabでは02を新版に差し替えてください。作品の移動時は画像フォルダと `progress/` を含めてください。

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
