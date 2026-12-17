**準備**　01・03・06・08でモデルを保存し、作品フォルダーをマイドライブの `LTX25_Colab/` に置きます。別のノートブックで同じ作品を同時に処理しないでください。①は新しいGPUランタイムで実行します。高速読み込みでは同じアカウントで追加認証し、16ファイル（約99.3 GB）を一時ディスクに転送します。転送できないグループはDriveを直接参照します。

②で作品とカットを選ぶと設定を読み込みます。上部でエンジン・生成方式・前後フレームの標準値を設定します。「標準」のカットには変更が反映されます。モデル切り替え、長い動画の生成、顔補修の際に内部エンジンが再起動することがあります。

**前後フレーム**　前・後とも初期値は0Fです。「1カット → 詳細」で各側を標準または0〜24Fに設定します。0Fを選ぶと作品標準が変わっても0のままです。「元の設定をロード」で両方とも標準に戻ります。冒頭が乱れる場合は前を3〜8F、歌い終わりが不自然な場合は後を数フレームから試してください。24Fが1秒です。追加部分は生成後に取り除くため、動画の尺と音声区間は変わりません。生成負荷が増え、特にFLF2Vでは最初と最後の構図が指定画像からずれる場合があります。出力は1秒以上、前後を含めて最大30秒です。

- **1カット**　プロンプトと人物参照を確認して生成します。参照画像は `project.json` と同じ階層の `references/` に置きます。PNG・JPEG・WebPの正面の顔写真を推奨します。2.5はMSR V2（必要時にpic1を補完）、2.3はBest Face IDを使います。「詳細」で強度、区間、Seedなどを変更できます。「元の設定をロード」はこのカットの下書きを初期化します。参照画像の一覧は動画を閉じずに更新できます。
- **バッチ**　選択したカットから順に、未生成の5件・10件・全件を指定します。実行順には秒数・エンジン・生成方式・新規／再生成・人物参照を表示します。対象に素材不足や設定不備がある場合は開始しません。番号から設定を開き、修正後にバッチへ戻ると元の開始位置に戻ります。「先頭に戻る」「生成済みも再生成」を併用しても各カットは1周に1回です。停止したら「残り○件を再開」で未保存の分から続行できます。「残りを解除して新規設定」で順番を組み直せます。再開用の順番はこのフォームだけで保持するため、セルは開いたままにしてください。
- **顔補修**　カットとテイクを直接選び、ファイル名を確認します。24 fps・30秒以内の標準サイズの動画で、顔が1人のものを推奨します。本人参照と再生は任意です。補修の「詳細」でも元テイクと本人参照を確認できます。元の音声を維持した新しい `_FIX_` テイクを保存し、補修前後を比較できます。
- **実行状況**　工程別の時間とメモリの観測最大値、現在のGPU・システムRAM使用量、ComfyUIのログ末尾を表示します。上へスクロールすると追従が止まります。区間を試聴しても直前の生成・補修の計測は残ります。生成エンジンの再起動もこのタブから行います。顔補修のFaceは代表画像、Segmentは動画区間、後の分数は各工程のステップです。

**テイク確認**　カットを選ぶと、未生成なら開始画像、生成済みなら最新テイクの先頭を表示します。顔補修では指定した補修元テイクの先頭を表示します。自動再生はしません。カットやテイクを変更すると、前の読み込みを中止します。待機中は選択した動画（16 MiB以下）も先読みします。それより大きい動画やバッチ中は先頭画像を表示し、再生操作で本体を取得します。

バッチ中は1件保存するたびに右の一覧に追加されます。実行順の「▶ 保存済み」の行をクリックするとそのテイクを再生します。生成中のカットや実行順は変わりません。生成の準備・保存中は読み込みが待機する場合があります。Driveで別途追加した動画を探すときは「動画一覧を更新」を押します。単体再生では更新日時が最新の動画が選ばれます。「顔補修」へ進むとプレビューで選んだテイクが補修元になります。

**不具合の報告**　フォームを閉じる前に「実行状況 → 診断ファイルを保存」を押します。最後に画面が受け取った設定・メモリ計測・進捗とシステムログから抽出した技術情報をJSONで保存します。素材、プロンプト、ログ全文は含めません。共有する前に内容を確認してください。自動送信はありません。

**終了**　未保存の下書きがある場合は、警告を確認して「戻る」で修正します。修正せずに終了した場合、その入力は失われます。保存済みの動画はそのまま残ります。Drive保存を確定してから、ランタイムを接続解除して削除してください。

動画は作品の `renders/`、下書きと記録は `progress/` に保存します。保存失敗時は同じランタイムで再試行してください。全編プレビューは本編の最新テイクをつなぎ、未生成とカットインを省きます。

**Setup**　Prepare 01, 03, 06 and 08. Upload the project to My Drive / LTX25_Colab. Start ① in a fresh GPU runtime. Fast loading uses a second authorization on the same account for 16 files (~99.3 GB), with direct Drive fallback by group. Use only one runtime per project.

In ② choose a project and a cut. Project defaults apply to inherited engines, methods and frame padding. Switching engines, long clips and repair can restart the internal backend.

**Frame padding**　Pre and Post default to 0F. In Single → Details, choose Default or 0–24 frames independently. Explicit zero overrides a project default. Load original settings restores inheritance. Try 3–8 frames before a distorted opening or a few after an abrupt vocal ending. At 24 fps, 24 frames equal one second. Padding is trimmed before saving, keeping the original duration and audio. It can increase memory and time and shift the framing at either end, especially with FLF2V. Output must be at least 1 second. The padded duration is limited to 30 seconds.

- **Single**　Edit the prompt, optionally select a portrait from `references/` beside `project.json` (PNG/JPEG/WebP). 2.5 uses MSR V2 with an automatic pic1 hint if needed. 2.3 uses Best Face ID. Details includes strengths, timing, seed and reset for the selected cut.
- **Batch**　Run up to 5, 10 or all eligible cuts in order. Check the duration, engine, method and reference for each item. Missing assets or invalid settings block the run. Click the cut ID to edit, then return to Batch to restore the start position. Wrapping with retakes visits each cut at most once. After stopping, resume the unsaved cuts or discard the queue to set a new order. Keep the form open. The remaining queue only exists in this form.
- **Face repair**　Select a cut and source take directly. Preview and identity are optional. Use a standard 24 fps clip up to 30 seconds, ideally with one visible face. Compare the original and the new `_FIX_` take with its original audio.
- **Monitor**　View stage durations, sampled peaks, current memory and the ComfyUI log tail. Scroll up to pause following. Listening to an audio range preserves the last run metrics. Restart the engine from this tab. Face and Segment counts precede the current step.

**Preview**　Selecting a cut shows its latest take at frame one, or its starting image if it has no takes. Face repair shows the chosen source take. Changing the selection cancels the old request. Playback starts only on request. When idle, the player also buffers the selected video up to 16 MiB. Larger files and batch previews show a still from the first frame until you press Play.

Each saved batch take appears in the preview list automatically. Click a ▶ Saved row to play the new take without changing the running cut or queue. Playback may wait during preparation or saving. Use Refresh videos to find files added separately in Drive. In single playback it selects the most recently modified video. Face repair uses the selected preview take.

**Reporting a problem**　Before closing the form, click Monitor → Save diagnostics. The JSON contains the most recent settings, sampled memory, progress and technical excerpts from the system log available to the form. Media, prompts and raw logs are excluded. Review the file before sharing. Nothing is sent automatically.

**Finish**　If warned about unsaved edits, go back and correct them before leaving or finish without them. Finish saving to Drive, then disconnect and delete the runtime.

New takes go to `renders/`, drafts and records to `progress/`. Retry failed saves in the same session. Sequence playback uses the latest available main takes and skips cut-ins.
