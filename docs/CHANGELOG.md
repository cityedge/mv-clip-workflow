# MV Clip Workflow v1.1.0

## v1.1.0 の主な変更

- **テイクを見ながら調整**　右の動画プレビューを広げ、左のカット一覧をコンパクトにしました。工程やログが増えてもフォームの高さが変わりません。次の生成に使う開始・終了画像と音声試聴は「1カット」にあります。
- **生成時の設定**　プレビュー中のテイクのエンジン、生成方式、前後フレーム、Seed、プロンプト、入力画像などを確認できます。過去のテイクは記録が残っている項目だけを表示します。
- **静止画**　作品内の開始・終了画像、人物参照、差し替え画像、スナップショットを一覧・拡大表示できます。左右キーでページをまたいで確認できます。
- **画像の再利用**　開始・終了画像を差し替えるときに4フォルダから選べます。以前PCから取り込んだ画像は「差し替え画像」から再選択できます。人物参照と顔補修でもPCの写真や作品内のスナップショットが使えます。補修後は「結果を再生」を強調します。
- **Windows版**　接続先のComfyUIからシステムログを取得し、実行状況と診断ファイルに反映します。取得できない環境ではその旨を表示します。

### v1.0.0 から更新する場合

既存の作品とモデルを使えます。Colabでは02を新版に差し替え、Windowsでは新しいZIPを別フォルダに展開してください。作品を移すときは `progress/` と画像フォルダを含めてください。開始・終了画像に選んだファイルはその場所から読み込むため、使用中の画像は移動・削除しないでください。診断ファイルは共有前に内容を確認してください。

### English

Generator now has a larger video preview and a stable workspace height. Edit inputs and audition audio in Single. Use Take settings to inspect the recorded inputs, prompts, seed and generation options for the displayed take. Older takes may have partial records.

Browse and enlarge images in Stills. Reuse project images for either endpoint, person references and face repair. Portraits can also be added from your computer. Windows Generator reads system logs from ComfyUI when available and includes an excerpt in diagnostics. Review diagnostics before sharing.

Keep existing projects and models. Replace notebook 02 or extract the new Windows ZIP into a separate folder. Keep the entire project together, including `progress/` and all image folders.

---

## MV Clip Workflow v1.0.0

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
