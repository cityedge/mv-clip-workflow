# MV Clip Workflow v0.7.0

## 日本語

ZIPを展開したら、PC版ChromeまたはEdgeで [素材整理アプリ](index.html) を開きます。初めての方は [利用ガイド・ダウンロード](manual.html) から始めてください。企画・画像生成プラグインと、CPU版2冊・GPU版3冊を同梱しています。[変更履歴](CHANGELOG.md)も参照できます。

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

## 制作の流れ

音源と歌詞を用意し、Sunoの同期歌詞があれば <a href="https://cityedge.github.io/suno_srt_downloader/" target="_blank" rel="noopener noreferrer">Suno SRT Downloader</a> でSRTの下書きを取得します。歌詞からタイミングを付ける場合や下書きを直す場合は、<a href="https://cityedge.github.io/srt-tap-timer/" target="_blank" rel="noopener noreferrer">SRT Tap Timer</a> で音源に合わせて記録し、SRTを保存します。2.5の初回のモデル準備は同梱の `01_Prepare_Models_CPU.ipynb` の①〜④で行い、Driveへの保存確定を待ちます。

1. 更新版のplan-colab-mvスキルで、`mv-production-plan.md`、`mv-video-plan.json`、JIZURA用の `jizura.srt` を受け取ります。字幕は編集用にプロジェクトフォルダーへ保存します。既存企画はその内容からJSONを追加できます。
2. 画像生成ZIPを解凍したフォルダーごと親プロジェクトに置けます。企画JSON・画像・音源はサブフォルダー内も検索します。内容の異なる企画JSONは相対パスで選べます。Drive用フォルダーは選んだ親プロジェクトの直下に作ります。編集開始前に行ってください。
3. `index.html` をPC版ChromeまたはEdgeで開きます。インストール・サーバー起動・Google認証は不要です。
4. 親プロジェクトフォルダーを開き、本編とカットインのコンテで素材を確認します。各カットに開始画像、FLF2Vには終了画像も並びます。ファイル名が一致すれば自動で対応し、別名の画像はその場で選択・プレビューできます。複数カットで同じ素材IDを使う場合、選択は連動します。共通音源はコンテ上部で選択・試聴できます。次回のフォルダー選択は、同じブラウザーで前回開いたプロジェクトフォルダーから始まります。
5. MVフォルダー名と各カットの準備状況を確認して「確認した素材を移動」を押します。コピーした内容を1MiBずつ照合し、project.jsonを書いた後で元ファイルを削除します。不足素材は未配置として残り、揃ったカットから生成できます。
6. 作成されたMVフォルダー**全体**を、Driveの `マイドライブ/LTX25_Colab/` にアップロードします。同名作品を重複アップロードしないよう、Drive側の配置を確認してください。
7. 選んだ組のGPU版をColabで開き、①でCPU側と同じDriveに接続します。高速読み込み（標準オン）では同じアカウントで追加認証し、モデルを一時ディスクに転送します。認証や転送ができなくても、揃った組は一時ディスク、残りはDriveから読み込みます。オフでは追加認証はありません。①の参照先を確認し、②で生成フォームを開きます。
8. フォーム上部の「一覧を更新」→作品→カット→「このカットを適用」→同じ行の右端の「MVクリップを生成」。受付・生成・保存の状態をボタンに表示します。下段の「動画を生成」は同じ入力で通常のoutputへ素材・設定・ZIPも保存します。生成後は「次の未生成カット」で進めます。生成は自動開始しません。

素材を追加したら親フォルダーへ置き、同じMVフォルダー名で整理を再実行します。移動記録から再開し、無関係な同名ファイルは上書きしません。別作品の同名フォルダーがある場合は名前を変更してください。
手動で対応を選んだあと「再確認」を押すと、まだ移動していない対応は完全一致に戻ります。
モデル用models・通常生成用outputというMVフォルダー名は使用できません。
新規フォルダー名では、作品名のピリオドと空白をアンダースコアにまとめます。同じ作品を旧版の初期名で整理済みの場合はその場所から再開します。同名候補は相対パスで表示します。直下を優先し、直下にない場合は相対パス順の先頭を選択します。ただし連番付きの名前に複数の候補があり、すべてサブフォルダー内にある場合は手動で選びます。選択したファイルだけを移動します。整理済みの作品フォルダーは検索から除きます。

```
親プロジェクト/
  mv-production-plan.md
  mv-video-plan.json
  作品名/                  ← このフォルダー全体をアップロード
    project.json
    move-journal.json
    audio/
    images/
    renders/C001_T01_LTX25_曲名_000_000-012_000.mp4   ← Colabで生成後
    progress/                  ← Colabの進捗・下書き
```

カット切替・手動入力への切替時にプロンプト等の変更をDriveの下書きへ保存します。ページを閉じるだけでは未保存の編集が失われます。上段はMP4をテイク番号付きで保存します。下段は実際のSeedを含むsettings.jsonを通常の出力フォルダーへ保存します。
未生成一覧は、同じ企画の保存成功記録を基準にします。実行中にランタイムが切れたカットは成功扱いにしません。
音源あり本編は従来の自動命名を初期値にし、実際の開始・終了時刻をファイル名に残します。配置自由のカットインはKI01等の名前とし、本編の0秒へ誤配置される時刻名を付けません。
保存失敗時は既存の再保存ボタンを使い、生成し直さないでください。進捗ファイルだけの失敗にも対応します。

全手動モード（I2V/FLF2V/LF2V/T2V、音源有無、長尺、復号方法、アップロード、プレビュー、取得、再保存、エンジン再起動、終了）を既存フォームから継承します。「カットの適用を解除」は現在の設定をカットの下書きに保存し、フォームの入力値を残します。解除後の編集は元のカットに反映されません。
作品・カットの切替ではモデルをアンロードしません。全画像の一括サムネイル化、音源全体のRAM読込、生成エンジンの二重起動はありません。JSONは最大2MiB、素材・カットは各1000件まで。素材選択後の前処理と生成は通常版のままです。**12秒超の生成前に行う既存のエンジン再起動ルールは維持**しています。

MDを機械解析しません。企画JSONの契約はスキル内のvideo-plan.md / video-plan.schema.jsonにあります。画像・音源の読める内容かどうかはColabの既存前処理でも検査されます。ローカル整理では存在・サイズ・コピー内容を検証します。

## English

Fast loading in GPU cell ① is enabled by default. Authorize the same account again to copy models to temporary disk. If authorization or transfer fails, complete groups stay local and the remainder use Drive. Uncheck to skip the extra authorization and read directly from Drive.

Open [MV Clip Prep](index.html) in desktop Chrome or Edge. The [English user guide](manual.html#en) covers timing lyrics with Suno SRT Downloader or SRT Tap Timer, planning shots, preparing images and models, generating MP4 takes and handing them to MV Clip Studio Web. The package includes five notebooks and the planning plugin.

The storyboard lists the main sequence in time order, followed by cut-ins. Select and preview each starting image within its cut. FLF2V cuts also show an ending image. Cuts that reuse an asset ID share its selection. When choosing a project folder again in the same browser, the picker starts in the last opened project folder. Choose the shared soundtrack once at the top and use each cut’s status to see which cuts are ready.

New folder names replace periods and whitespace with underscores. Previously organized projects can resume in their original folders. Media matching includes subfolders and skips prepared MV folders. Duplicates show relative paths. The root file wins by default, followed by the first relative path in sorted order. For numbered filenames with multiple candidates only in subfolders, select a file manually.

Create the Markdown production plan, mv-video-plan.json and jizura.srt with the planner. Keep the subtitles in the project folder for JIZURA. Place the extracted image folder inside your project. The app finds the plan JSON and media in subfolders. If plans differ, select one by its relative path. The Drive folder is created directly inside the project root. Open index.html in desktop Chrome or Edge, select that folder, resolve any missing names and move matched media. No server, Python, Node or Google authentication is needed.

Upload the entire resulting MV folder to My Drive/LTX25_Colab. Open the MV GPU notebook, initialize as usual, refresh the project list, select a ready cut, apply it and press Generate MV clip. The upper button shows status and saves only an MP4 directly in renders. The lower Generate video button always saves the full package under output. Use notebooks 03 and 04 for 2.3 or 01 and 02 for 2.5. Use 05 to switch models with both sets installed. All three GPU notebooks share drafts, completion and take numbers. Finish saving and delete the runtime before switching notebooks. Missing cuts stay disabled; retrying a generation creates another take. Save failures use the existing retry-save action.

The app verifies copies in bounded 1MiB chunks before deleting originals. Interrupted moves can resume. Unrelated files are never overwritten. Draft prompt/seed/time edits save when switching cuts or choosing Unapply cut. Unapplying keeps the form values for independent edits. Closing the page does not save current edits. Original plans remain unchanged; ordinary output packages include actual settings and seeds.

All existing manual controls remain available. Navigation adds only small JSON and form state; it does not preload media, create another engine or unload models. The existing pre-generation restart policy for clips over 12 seconds remains unchanged. Local verification cannot establish real Colab GPU/RAM performance; validate a short project on Colab before a full production run.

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
