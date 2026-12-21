# MV Clip Workflow v1.4.0

## v1.4.0 の主な変更

- **アップスケールにLiveActionSR Qualityを追加**　色面を滑らかに仕上げたい場合やセルアニメ調の映像にはLiveActionSR（FHD・720p）、細かな質感を残したい場合には従来のEfRLFN（FHD・WQHD）を試せます。両方あるときの初期値はLiveActionSRのFHDです。同じテイクを両方で処理しても、出力と履歴は別々に残ります。
- **歌唱ガイドに「音源参照なし」を追加**　曲の区間と原曲の試聴を保ち、生成モデルに音を渡さずに映像を作ります。保存するMP4には原曲が入ります。無音のクリップには「音源なし」を使います。
- **Windows版の「アプリの終了」**　接続欄の右上からGeneratorのローカルサーバーを停止できます。接続中はGPUメモリを解放するか選べます。ComfyUIは起動したままです。終了表示を確認してタブを閉じてください。

### v1.3.0 から更新する場合

- **Colab**　新版の01を同じDriveに接続します。ボーカル分離とEfRLFNが配置済みなら、追加で自動選択されるのはLiveActionSR Quality（約192 KB）だけです。「選択分を取得」→「保存を確定して終了」と進み、新版の02を起動します。既存のLTXの再取得や再認証は不要です。
- **Windows**　新しいフォルダーに展開し、既存の環境とモデルを指定します。LiveActionSRを使う場合は `MODEL_LIST.md` のリンクから `quality.safetensors` を取得し、アプリの `models/upscale_models/` に置きます。
- **既存作品**　EfRLFNだけでも引き続き使えます。従来の `upscaled/FHD/` と `upscaled/WQHD/` はそのままです。LiveActionSRは `upscaled/FHD2/` と `upscaled/720P/` に保存し、ファイル名に `UP_FHD2` と `UP_720P` が付きます。

### English

- LiveActionSR Quality adds a smoother finish for FHD and 720p, including cel-style animation. EfRLFN remains available for textured FHD and WQHD. LiveActionSR FHD is the default when installed. Each output has its own folder and processing history.
- **No audio guide** keeps the song timing and original mix in the saved MP4 while generating the visuals without audio conditioning. Choose **No audio** for a silent clip.
- **Exit app** stops the Windows Generator server with optional GPU memory release. ComfyUI keeps running. Close the browser tab after confirmation.
- **Upgrading**　Run the new CPU notebook 01 on the same Drive, download selected files, finish saving and start the new GPU notebook 02. Only the 192 KB model is added if vocals and EfRLFN are already present. On Windows, extract into a new folder and see `MODEL_LIST.md` for `models/upscale_models/quality.safetensors`. Existing EfRLFN projects work without the new model.

## v1.3.0 の主な変更

- **カットの変更**　「1カット」でI2VとFLF2Vを切り替え、終了画像を指定できます。「歌唱ガイド」で音源の有無も変更できます。設定はカットごとに保存され、バッチにも反映されます。
- **別撮りを追加**　「＋ カット追加」で白紙から作るほか、既存カット、設定の記録がある生成テイク、プレビュー中のフレームを使えます。追加カットは `AD001` から採番します。一覧から削除しても、画像や生成済みの動画は残ります。
- **同じカットを1〜4回生成**　右下の回数を選ぶと、各回を別テイクに保存します。Seedが `-1` なら毎回ランダム、固定値なら指定値から1ずつ増やします。「この生成後に停止」で現在のテイクまで保存できます。バッチは各カット1回です。
- **Colabの精密計測**　02末尾の計測ツールに、メモリやI/Oの待ち時間、ページ回収、スワップ、計測間隔の空きを追加しました。

### v1.2.1 から更新する場合

Colabでは02を差し替え、新しいランタイムで①から実行します。Windows版は別フォルダーに展開してください。既存のモデルと作品を使えます。新しいカットの設定と追加カットは `progress/` に保存されます。作品を移すときは `project.json`、素材、`renders/`、`progress/` を含む作品フォルダー全体を移してください。

### English

- Switch between I2V and FLF2V, set the end image and turn audio on or off in Single. Batch uses the saved choices.
- Add alternate shots from scratch, a cut, a take with recorded settings or a preview frame. IDs start at `AD001`. Removing an extra keeps its media.
- Generate up to four takes of one cut. Seed `-1` draws a new random value each time. A fixed seed increments by one. Stop after take finishes the current take. Batch runs each cut once.
- The optional Colab diagnostics in 02 now include memory and I/O pressure, reclaim, swapping and sampling gaps.
- Replace notebook 02 and start a fresh runtime, or extract the Windows ZIP into a new folder. Reuse existing models. Move the entire project folder, including `progress/`, to keep added cuts and settings.

## v1.2.1 の主な変更

- **Colabのタイムアウト復旧**　1カット・バッチの動画生成中、ComfyUIに処理状況を問い合わせても応答がない場合は、ComfyUIを再起動し、同じ設定とSeedで再生成します。成功すればバッチを続行します。再試行はプロセス終了や対象のGPUエラーと合わせて1回までです。「今すぐ中止」や保存失敗では再生成しません。
- **応答待ち時間**　初期値は30秒で、詳細設定で5〜120秒の範囲で変更できます。「再接続の試行回数」は廃止しました。生成に30秒以上かかっても、状況確認に応答があれば続行します。Windows版では外部のComfyUIを自動停止・再起動しません。
- **標準エンジン**　Colab・Windowsともに、両方使える場合の初期値をLTX 2.3に変更しました。作品標準を保存していない既存作品にも適用されます。保存済みの作品標準とカットごとの指定は維持されます。

### v1.2.0 から更新する場合

Colabでは02を新版に差し替え、新しいランタイムで①から実行してください。Windows版は別フォルダーに展開してください。モデルの再取得は不要です。これまでLTX 2.5を使っていた作品では、再生成前に画面上部の「作品標準」を確認してください。

### English

- If a job status check times out during Single or Batch generation, Colab restarts ComfyUI and retries with the same settings and seed. A successful retry resumes the batch. Timeouts, process exits and supported GPU errors share one retry. Manual cancellation and save failures do not trigger regeneration.
- The status timeout defaults to 30 seconds (adjustable from 5 to 120 seconds). The separate retry count has been removed. The timeout does not limit render duration. Windows leaves the external ComfyUI server running.
- With both engines available, projects without a saved default now open with LTX 2.3. Saved project defaults and cut overrides are preserved. Check the engine before regenerating older projects.
- Replace notebook 02 and start a fresh runtime, or extract the Windows ZIP into a new folder. Existing models can be reused.

## v1.2.0 の主な変更

- **MSRの冒頭補正**　LTX 2.5で人物参照（MSR V2）を使うと、冒頭の乱れを避けるため、初期設定では前に12F（0.5秒）追加して生成し、保存時に切り落とします。先頭の構図は開始画像からずれる場合があります。保存する動画の長さと音源区間は変わりません。
- **精密計測（Colab）**　02の末尾に任意の計測ツールを追加しました。カット間や生成終了後を含め、システムRAM、GPUメモリ、ComfyUIのプロセスなどを記録し、CSVとグラフ付きHTMLを保存できます。

- **Colabの連続生成**　毎回の動画生成後にComfyUIへ `/free` を送る処理を初期設定でオフにしました。従来の動作は「詳細設定」→「動画生成後のメモリ解放（/free）」で選べます。解放中にシステムRAMの使用量が急増する場合があります。エンジン切り替え、FLF2V、長尺の再起動条件は従来どおりです。
- **応答待ちと再接続**　Colab・Windows共通で、動画生成や顔補修の状況確認が一時的に失敗した場合は同じジョブを再確認します。「詳細設定」で応答待ち時間と再接続の試行回数を変更できます。進捗表示が切れても生成結果を確認します。
- **自動復旧**　Colabの1カット・バッチ生成前にComfyUIの停止を検出すると起動し直します。推論中のプロセス終了と従来の対象GPUエラーを合わせて、同じ設定とSeedで最大1回再試行します。中止や保存失敗による再生成は行いません。
- **エラー報告を保存**　Colab・Windowsの「実行状況」で、従来の診断ボタンから処理概要、メモリ、ComfyUIの応答、ログの技術情報をまとめたJSONを保存できます。Generatorが応答しないときは画面の最終記録を使います。Colabでは終了コードとOS全体のOOMキル回数も記録します。回数だけでは終了したプロセスを特定できません。
- **回復済みの警告**　GPUメモリ確保の再試行に成功した `cudaMallocAsync` の警告を報告用JSONに記録します。エラーとは別に、取得件数、ログ時刻、推定できたカット番号と工程を確認できます。
- **Windows版**　従来どおり外部のComfyUIに対して通常生成後の解放要求や自動再起動は行いません。手動のモデル解放は引き続き使えます。

### v1.1.0 から更新する場合

Colabの02を差し替え、新しいランタイムで①から実行してください。モデルの再取得は不要です。以前の詳細設定を引き継ぎます。既存作品にもMSRの標準値12Fを適用します。従来の前フレーム数で再生成する場合は「カット詳細」の「MSR 前フレーム」にその値を指定してください。動画生成後のメモリ解放はオフ、応答待ち時間は30秒、再接続は追加5回で始まります。

### English

The optional Memory trace panel at the bottom of notebook 02 records memory and process changes during and between jobs. Download the CSV or a standalone HTML report with charts.

In Monitor, Save error report exports a JSON summary of the operation, memory, ComfyUI responsiveness and recent technical log excerpts on Colab and Windows. The form falls back to the last browser sample if Generator does not respond.

LTX 2.5 with a person reference (MSR V2) generates 12 extra frames (0.5 s) at the start by default and trims them to reduce opening artifacts. The first visible frame may differ from the start image. The saved duration and audio interval stay unchanged. Existing projects also inherit 12F unless the cut specifies an MSR value.

Colab and Windows retry status checks for the same generation or face repair job. Advanced settings control the response timeout (30 seconds) and additional attempts (5 by default). Result checks continue if live progress disconnects.

Recovered `cudaMallocAsync` warnings are listed separately with their count, log timestamps and estimated cut and phase when available.

The Colab Generator now keeps models between cuts by default. Advanced settings can restore the previous post-generation `/free` request, which may briefly increase system RAM usage. Existing preventive restart rules still apply. Single and batch generation restart a stopped ComfyUI before inference. If the process exits during inference, it shares the single same-seed retry with recognized GPU errors. Diagnostics report exit codes and system-wide OOM kills. Windows continues to use an externally managed server. Replace notebook 02 and start a new runtime. Existing models and preferences are reusable.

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
