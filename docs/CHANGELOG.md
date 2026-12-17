# MV Clip Workflow v1.0.0

音源、セクション付き歌詞、歌詞SRTから、編集に使うMVクリップを作るためのセットです。最初に標準ZIPを展開し、`manual.html` を開いてください。

## v0.7.0からの主な変更

- **企画・画像・字幕**　平均10秒、8秒、6秒のほか、字幕単位でカットを組めます。動画に使う人物参照を企画で指定し、画像生成後の素材一式をPrepに渡せます。`jizura.srt` は企画時に保存します。
- **MV Clip Prep**　人物参照のある企画を読み込み、カットごとの素材と音源を確認できます。選択した素材は作品フォルダーに移動します。元の配置を残す場合はコピーを使ってください。
- **01 MV Clip Downloader**　CPUでDrive上のモデルを確認し、使う機能の不足分を取得します。
- **02 MV Clip Generator**　LTX-2.5とLTX-2.3を選択して起動できます。人物参照、前後フレーム、ボーカル分離、顔補修、FHD・WQHDへのアップスケールに対応しました。
- **テイクの比較と再生成**　単体・全編プレビューから対象を選び、設定を調整して再生成できます。テイク別のSeed確認、スナップショット、開始・終了画像の差し替えにも対応しました。
- **Windows版**　Generatorだけを別ZIPで配布します。Python、NVIDIA GPU、同じPC上のComfyUI v0.37.0以上が必要です。導入方法は同梱の `README_JA_EN.md` と `MODEL_LIST.md` を参照してください。

## 旧版の作品を使う場合

既存の `LTX25_Colab/` をそのまま使えます。01で不足モデルを確認し、02で作品を開きます。旧版との同時書き込みは避け、移行前に作品フォルダーをバックアップしてください。人物参照を指定した企画にはv1.0.0のPrepを使います。

モデルや音源は同梱していません。各モデルと使用素材の利用条件はご自身で確認してください。

## English

Extract the standard ZIP and open `manual.html`. Plan cuts by average duration or lyric timing, prepare portrait references with the plugin and verify your media in Prep. Prep moves the selected files, so use copies to preserve the originals.

Use 01 on CPU to check and download missing models, then 02 on GPU to generate with LTX-2.5 or LTX-2.3. Generator adds portrait conditioning, extra frames, vocal isolation, face repair and FHD/WQHD upscaling. Review takes, check seeds, save snapshots and replace input images before regenerating a cut.

Back up existing projects and reuse `LTX25_Colab/`. Avoid concurrent writes. The separate Windows ZIP contains Generator only and requires Python, an NVIDIA GPU and ComfyUI v0.37.0 or newer. Models and media are separate. Check the applicable terms before use.
