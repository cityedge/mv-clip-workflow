# MV Clip Workflow 変更履歴

## [v1.3.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.3.0)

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

## [v1.2.1](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.2.1)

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

## [v1.2.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.2.0)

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

## [v1.1.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.1.0)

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

## [v1.0.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v1.0.0)

- 企画段階で人物参照を指定し、画像生成からPrep、Generatorまで同じ素材IDで引き継げます。字幕に合わせるカット割りとJIZURA字幕の生成に対応しました。
- Colabを01 Downloaderと02 Generatorに統合しました。LTX-2.5と2.3を選択し、顔補修、ボーカル分離、アップスケールを利用できます。
- 単体・全編プレビューと再生成対象が連動します。テイクのSeed、画像差し替え、スナップショット、前後フレーム、個別中止に対応しました。
- Windows用Generatorを別ZIPで配布します。同じPCにComfyUI v0.37.0以上が必要です。
- 既存作品はバックアップ後、同じ `LTX25_Colab/` のまま01で不足モデルを確認し、02で開きます。旧版との同時書き込みは避けてください。

[標準セット](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.0.0/MV_Clip_Workflow_v1.0.0.zip) · [Windows版](https://github.com/cityedge/mv-clip-workflow/releases/download/v1.0.0/MV_Clip_Generator_Local_Windows_v1.0.0.zip) · [利用ガイド](https://cityedge.github.io/mv-clip-workflow/manual.html)

## [v0.7.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.7.0) · 2026-12-14

### #05でLTX 2.5と2.3を使い分ける

- CPU版の01と03で両方のモデルを準備すると、GPU版の05で作品の標準エンジンとカットごとの例外を指定できます。両方を準備済みなら再取得は不要です。単独利用は従来どおり01＋02または03＋04です。
- 05の高速読み込みは11ファイル、計約80.4 GBを対象にし、作業用に別途12 GiBを確保します。切り替えが必要な生成の直前にComfyUIを再起動します。バッチはカット順で進みます。

### GPU版02・04・05の共通変更

- 作品の標準生成方式は8＋3です。カットごとに「標準に従う」、8＋3、フル8を選べます。旧版の8＋3は標準に従い、フル8は個別指定として残ります。
- 「生成済みも再生成」で既存MP4を残して別テイクを作れます。「末尾で先頭に戻る」と併用しても1回のバッチで各カットは最大1回です。
- 作品の `renders/` から全テイクの単体再生と、本編の最新テイクの連続再生ができます。プレビューの読み込みだけを中止できます。
- 選択したカットが未適用のときは「未ロード」と表示します。ステータスと工程表を個別設定の上に移し、現在のメモリ使用量と合計時間を追加しました。
- 02・04で同じカットの下書きを保存しても、05で指定したエンジンを保持します。作品フォルダーと企画JSONはそのまま使えます。

**English** — Use 01 and 03 to prepare both model sets for the new dual GPU notebook 05. Single-model pairs 01/02 and 03/04 still work. GPU notebooks now support project and cut method choices, batch retakes, cancellable clip previews, selection warnings, current memory and total stage time.

## [v0.6.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.6.0)

- LTX-2.5（02）とLTX-2.3（04）で高速読み込みを標準でオンにしました。①でDriveに接続したら、同じアカウントで追加認証してください。環境構築と並行してモデルをColabの一時ディスクへ転送します。
- 認証や転送ができない場合は、検査を通った組を一時ディスクから、残りをDriveから読み込みます。①のチェックを外すと、追加認証なしで従来の直接読み込みを使えます。
- GPU版の冒頭説明を「初回準備・使い方」にまとめ、初期状態で折りたたみました。①の起動セルはそのまま操作できます。
- v0.5.0でモデルを準備済みなら、使用するGPU版だけを新しいランタイムで開いてください。CPU版の再実行や作品フォルダーの作り直しは不要です。

## [v0.5.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.5.0)

- 両GPU版で標準の8＋3と、最終解像度で1パスのフル8（F8）を選べます。方式を変更すると適用中のカットに保存します。未設定・旧下書き・初期化時は8＋3です。
- F8のMP4はモデル名に続けて `_F8_` を付け、生成記録にも方式を保存します。テイク番号と生成済み判定は方式間で共有します。
- LTX-2.3 INT8 ConvRot用のCPU・GPU版を追加。2.5版と `LTX25_Colab` 内の作品・下書き・生成済み判定を共有します。
- ノートブックは2.5版を01・02、2.3版を03・04の順に配置。2.3版のCPUでは②で配布元と利用条件を確認後、チェック操作なしで③を実行できます。
- 2.3版のテキストエンコーダーにStick9190のGemma 3 12B IT INT8 ConvRotを採用。旧試作版の利用者は更新後のCPU版で新しい1ファイルを追加してください。
- 両版のMP4と生成記録に `LTX23` または `LTX25` を追加。カットのテイク番号は旧版を含めて通算します。
- 生成の中止でエンジンが停止した場合、同じランタイムで次の生成を開始するときに再起動します。

## [v0.3.1](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.3.1)

- GPUフォームで、バッチが末尾に達したら先頭へ戻り、残りの未生成カットを探すか選べるようになりました。

## [v0.3.0](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.3.0)

- GPUフォームに選択カット以降の未生成5件・10件・全件を順番に生成する操作と、現在のカットの保存後に停止する操作を追加。

- MV Clip Prepの素材移動ボタンの直前に本編プレビューを追加。照合した静止画を曲に合わせて再生・シークでき、FLF2Vは区間の中央で終了画像へフェードします。

## [v0.2.10](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.2.10)

- GPUフォームに「元の設定をロード」を追加。選択したカットのプロンプト・時刻・Seedなどを企画値・フォーム初期値に戻し、次に開いたときにも反映します。生成済みテイクは引き続き使えます。

## [v0.2.9](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.2.9)

- I2Vカットに保存された値が、次のFLF2Vカットの「参照画像の処理前にGPUメモリを確保」をオフにする問題を修正。FLF2Vは初期値オンで、同じカットに保存済みの選択があればそれを復元します。

## [v0.2.8](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.2.8)

- 同梱プラグインをv0.6.0に更新し、JIZURA用字幕スキルを追加。企画完了時に制作指示書・動画企画JSON・`jizura.srt` を個別に受け取れます。既存企画への字幕追加や、間奏の表示語だけの修正にも対応します。

## [v0.2.7](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.2.7)

v0.2.4〜v0.2.7で開発した次の変更をまとめて配布しました。

- **v0.2.7**　連番付きファイル名に複数候補がある場合、プロジェクト直下の候補を初期選択します。候補がサブフォルダーにしかない場合は、相対パスを見て選べます。
- **v0.2.6**　画像ZIPを展開したサブフォルダーからも企画JSONを検出します。Drive用フォルダーの作成先は、利用者が選んだプロジェクトの直下です。
- **v0.2.5**　企画の受け渡し時に、内蔵・外部サービス両方の画像生成手順を案内。画像生成の途中成果を累積ZIPで受け取り、未完成分から再開できるようにしました。
- **v0.2.4**　確認済みのローカル名と、アップロード時のファイル名候補を区別。末尾に `(1)` などが付いた旧企画JSONもPrepで照合できます。

## [v0.2.3](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.2.3)

- GPUノートブックの「② 動画を作る」で手動入力の説明を折りたたみ、通常のカット生成時にフォームへ進みやすくしました。

## [v0.2.2](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.2.2)

- 「手動入力に切り替え」を「カットの適用を解除」に改称し、解除時にフォームの値が残ることをガイドに記載。MVクリップ生成フォームの見出し・一覧更新ボタンの配置を整え、作業終了時のランタイム削除を案内しました。

## [v0.2.1](https://github.com/cityedge/mv-clip-workflow/releases/tag/v0.2.1)

- `mv-clip-workflow` プラグイン、素材整理アプリ、CPU・GPUノートブック、日英ガイドを一式で配布。「利用ガイド・ダウンロード」からReleaseのZIPを取得できます。
- 独立パッケージの初期構成は [v0.2.0のソース](https://github.com/cityedge/mv-clip-workflow/tree/26ebe5e) にあります。
