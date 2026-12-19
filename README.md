# MV Clip Workflow v1.3.0

音源と歌詞からMVのカットを企画し、人物参照を使ってクリップを生成します。Google ColabとWindows版Generatorで同じ作品フォルダーを使えます。

**[MV Clip Prep を開く](https://cityedge.github.io/mv-clip-workflow/)**　・　[利用ガイドとダウンロード](https://cityedge.github.io/mv-clip-workflow/manual.html)　・　[English guide](https://cityedge.github.io/mv-clip-workflow/manual.html#en)

## ダウンロード

| ファイル | 内容 |
| --- | --- |
| [標準セット ZIP](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.3.0/MV_Clip_Workflow_v1.3.0.zip) | 企画・画像生成・字幕の3スキル、Prep、ColabのCPU・GPUノートブック、日英ガイド、企画例 |
| [Windows版 Generator ZIP](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.3.0/MV_Clip_Generator_Local_Windows_v1.3.0.zip) | ローカル生成用のアプリと導入資料。Python、NVIDIA GPU、ComfyUI v0.37.0以上が必要です。企画とPrepには標準セットを使います。 |

どちらもモデルと制作素材は別途用意します。[リリースとSHA-256](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.3.0) · [旧版 v0.7.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.7.0)

## v1.3.0 の主な変更

- **カットの変更**　「1カット」でI2VとFLF2Vを切り替え、終了画像を指定できます。「歌唱ガイド」で音源の有無も変更できます。設定はカットごとに保存され、バッチにも反映されます。
- **別撮りを追加**　「＋ カット追加」で白紙から作るほか、既存カット、設定の記録がある生成テイク、プレビュー中のフレームを使えます。追加カットは `AD001` から採番します。一覧から削除しても、画像や生成済みの動画は残ります。
- **同じカットを1〜4回生成**　右下の回数を選ぶと、各回を別テイクに保存します。Seedが `-1` なら毎回ランダム、固定値なら指定値から1ずつ増やします。「この生成後に停止」で現在のテイクまで保存できます。バッチは各カット1回です。
- **Colabの精密計測**　02末尾の計測ツールに、メモリやI/Oの待ち時間、ページ回収、スワップ、計測間隔の空きを追加しました。

### v1.2.1 から更新する場合

Colabでは02を差し替え、新しいランタイムで①から実行します。Windows版は別フォルダーに展開してください。既存のモデルと作品を使えます。新しいカットの設定と追加カットは `progress/` に保存されます。作品を移すときは `project.json`、素材、`renders/`、`progress/` を含む作品フォルダー全体を移してください。 [変更履歴](CHANGELOG.md)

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
