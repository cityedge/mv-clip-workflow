**準備**　CPU版10で使うエンジンと機能を選び、必要なファイルを揃えます。人物参照は各エンジンに含まれます。従来の01・03・06・08で保存済みのファイルもそのまま使えます。作品とモデルの置き場所はマイドライブの `LTX25_Colab/` です。同じ作品を別ランタイムで同時に処理しないでください。

**① 選択して起動**　LTX を最低1つ選びます。顔補修は任意です。高速読み込みは同じGoogleアカウントで追加認証し、一時ディスクに転送します（全選択時は約99.3 GB、別に12 GiBを確保）。オフの場合はDriveから直接参照します。転送失敗時は検証済みのフォルダーを使い、残りはDriveを参照します。進捗のGB表示には再利用分を含みます。最後に「起動ログ」で参照先を確認できます。

選んだ機能のうち、ファイルが不足しているものやサイズが合わないものは今回だけ無効になります。対象の機能は起動画面に、該当ファイルは「起動ログ」に表示されます。選んだLTXがどれも使えない場合は、配置済みのLTXを選び直すか、CPU版10で不足分を取得して①をやり直します。

**カットの変更と追加**　「1カット」でI2VとFLF2Vを切り替えます。同じカットを曲に合わせたまま別テイクにするには、「歌唱ガイド」で「音源参照なし」を選びます。開始・終了秒と原曲の試聴を保ち、映像生成には音源を渡しません。保存MP4には原曲が入ります。「音源なし」は長さを秒数で指定し、無音で保存します。FLF2Vでは終了画像を指定します。「＋ カット追加」で別撮りを作れます。作品を移す場合は `progress/` と素材も一緒に移してください。

**複数テイク**　生成ボタンの横で1〜4回を選びます。Seedが−1なら毎回ランダム、固定値なら1ずつ増やします。「この生成後に停止」で現在のテイクを保存して終了します。バッチは各カット1回です。

**歌唱ガイド（任意）**　ボーカル分離とアップスケールのモデルはCPU版10で必ず取得します。11では使いたいときだけ実行します。②で作品を選び、上部の「歌唱」にある「ボーカル分離」を押します。CPUで全曲を一度だけ処理します。初回のみ実行ライブラリを準備します。

「要Demucs」と表示されたら、ボタンにマウスを重ねてモデルの配置先を確認してください。配置後に作品名の横の「↻」を押すと再確認できます。作品の `stems` に有効な分離結果があれば、モデルがなくても使えます。

分離が完了すると、同じ位置で作品標準の「原曲」（初期値）か「ボーカル」を選べます。「1カット」の「歌唱ガイド」で音源を参照するカットには「標準」「原曲」「ボーカル」を指定できます。試聴と生成のガイドだけが切り替わり、保存するMP4の音声は原曲のままです。音源なしのカットには適用しません。

**人物参照**　新しいPrepで整理した参照付き企画では、カットごとに指定された顔画像を自動選択します。保存した個別設定があればそちらを優先し、「元の設定をロード」で企画の指定に戻せます。企画で指定した画像が不足する場合はPrepで補って作品フォルダーを更新してください。別の画像を使うときは「人物参照」の「PCから取得…」で選ぶと、作品の `references/` に追加され、このカットの下書きに選択が保存されます。

**表示言語**　①の実行後、進捗パネル右上で日本語と英語を切り替えられます。選んだ言語で②が開きます。②でも個別に変更できます。

**アップスケール**　②で「アップスケール」を開きます。通常は「最新テイク一式」と FHD を選び、下の処理ボタンを押します。カットインも含めて各カットの最大テイク番号を使います。過去のテイクもまとめるなら「全テイク」、特定の1本だけなら「個別テイク」を選び、右の「テイク確認」で指定します。カット番号とテイク番号を判別できる `renders` 直下の24 fps動画が対象です。

LiveActionSR Quality（2倍・滑らかな仕上がり）はFHD（標準、保存先 `FHD2`）と720p（`720P`）、EfRLFN（4倍・質感を残す仕上がり）はFHD（`FHD`）とWQHD（`WQHD`）を選べます。2種類のFHDは同じテイクでも別に保存されます。横長は720pが1280×720、FHDが1920×1080、WQHDが2560×1440。中央を16:9に調整し、縦長は9:16で縦横が逆になります。正方形は切り取らず、それぞれ960、1440、1920ピクセル四方です。24 fps、フレーム数、音声を維持します。 LiveActionSRが未配置でもEfRLFNは使えます。追加するにはCPU版10の「選択分を取得」で `quality.safetensors` を取得し、保存を確定して②を再実行します。EfRLFNは未配置なら自動取得します。失敗時は [EfRLFN-4x-model.pt](https://drive.google.com/file/d/1vJgrsz62IAMeS9i2ChDhQGO6UO1ZUXhr/view) を `LTX25_Colab/models/upscale_models/` に置き、再試行します。

処理済みのテイクは右ペインの再生ボタンで確認できます。**未生成と未処理が両方0** なら、最新テイクが揃っています。保存確定後、作品の `upscaled/` から選んだ出力フォルダーをまるごとダウンロードします。以前に処理した別テイクも残ります。

ファイル名はテイク番号の直後に `UP_FHD2`、`UP_720P`、`UP_FHD`、`UP_WQHD` のいずれかが入ります。例として、`renders/` の `C013_T02_LTX25_曲名_095_126-103_482.mp4` をEfRLFNのFHDにすると `C013_T02_UP_FHD_LTX25_曲名_095_126-103_482.mp4` になります。末尾の配置時刻は変わりません。旧版で元動画と同名のまま保存した出力も使えます。新しい名前に切り替えるには「個別テイク」で上書きして再処理します。

中止したら同じ条件で再実行してください。保存済みの動画は `progress/upscale/` の記録と照合してスキップします。元動画を更新した場合は再処理します。同名の出力が記録と一致しない場合は退避するか、「個別テイク」で対象を確認して上書きします。Drive上で動画を変更した場合は「動画一覧を更新」を押してください。

**テイクの削除**　生成・補修・保存が終わったら、右の「テイク確認」でカットとテイクを選び「削除」を押します。プレビュー側のカット番号とファイル名を確認してください。同じカットに2本以上あるときだけ削除できます。最後の1本と下書きは残ります。削除はアプリから取り消せません。

削除対象は選んだMP4、対応するサムネイル、`upscaled/` 内の4種類の出力フォルダー直下にある同じテイクのMP4（新旧両方の名前）です。別テイクとして保存した顔補修結果と、試験用12が実行ごとに保存したフォルダーは残ります。最新テイクは残った最大番号です。発行済み番号は `progress/take-numbers.v1.json` に記録します。記録を保つため `progress` を残し、同じ作品を複数のランタイムや旧版から同時に操作しないでください。

**機能の追加**　生成・保存とバッチが終了してから、①で追加する機能をチェックして再実行し、②も再実行します。ランタイム内の検証済みファイルを再利用してエンジンを起動し直します。チェックを外しても一時ファイルはランタイム削除まで残ります。フォームを再実行すると一時停止したバッチの残り順はリセットされます。

CPU版10とGPU版11に別々のランタイムを確保できれば、11で生成中に10で不足分を追加できます。同じDriveフォルダーを指定し、使用中のモデルはそのまま残します。10で「保存を確定して終了」を押し、「保存完了」を確認します。11は「終了」を押さずに、作業が終わってから①→②を実行します。同期直後に追加分が見つからない場合は、少し待って①を再実行してください。

**ComfyUIを再起動**　②の「詳細設定」または「実行状況」から、現在のモデル構成のままComfyUIを再起動できます。追加モデルを有効にするには①→②を実行します。構成が変わると①が自動で再起動するため、手動再起動は不要です。

**作品標準**　両方使える場合、作品標準が未設定ならLTX 2.3で開きます。単独起動時は「標準」のカットは今回選択したエンジンを使い、Driveの作品標準は変更しません。未選択のエンジンを個別指定したカットは、設定を変更するか①で追加してください。

**詳細設定**　②の「詳細設定」は全作品共通です。「保存して適用」で `LTX25_Colab/settings/mv-clip.json` に保存し、次の処理から使います。「初期値に戻す」も保存して確定します。生成中や保存待ちの間は変更できません。

- 動画の復号には標準の `VAEDecode` を使います。旧版の下書きにある復号方式の指定は無視します。
- FLF2Vでは使用済みのエンジンを生成前に再起動し、画像を取り込むVAE用に最低4 GiBの空きを要求します。旧カットのGPUメモリ確保設定より、ここで選んだ値を優先します。処理時間が延びる場合は「通常の条件のみ」「従来」に変更できます。
- 長尺の初期値は前後フレーム込みで12秒超です。1〜30秒を指定できます。エンジンの切り替えを含め、生成前の再起動は最大1回です。
- MP3は初回の試聴または生成で全曲を一時WAVに展開し、そこから切り出します。原曲と字幕の時間差がある場合は別途調整してください。
- 「動画生成後のメモリ解放（/free）」は初期値がオフです。同じエンジンでの連続生成ではモデルを再利用します。従来のオンに戻すと、解放中にシステムRAMが急増することがあります。作業の区切りでメモリを空けるには「ComfyUIを再起動」を使えます。
- 1カット・バッチでは、停止しているComfyUIを生成前に復旧します。推論中に応答タイムアウト（初期30秒）、プロセスの終了、対象のGPUメモリ不足、CPUとGPUの配置不一致を検出すると、ComfyUIを再起動して同じ設定とSeedで合わせて1回だけ再試行します。中止や保存失敗は対象外です。停止・エラー時は再起動前に「実行状況」→「エラー報告を保存」を押し、報告用JSONを確認してから共有してください。終了コードとOS全体のOOMカウンターは原因の切り分けに使えます。

**Setup**　Prepare the engines and optional features with CPU notebook 10. Each engine includes person reference. Existing files from 01, 03, 06 and 08 are reused. Keep models and projects under My Drive / LTX25_Colab. Use one runtime per project. Select at least one engine. Fast loading uses additional authorization with the same account and needs up to 99.3 GB plus 12 GiB reserve. Disable it for direct Drive access. Unavailable transfer groups fall back to Drive. The total includes reused weights.

Setup skips selected features with missing or incorrectly sized files. The loader lists skipped features and identifies affected files in the setup log. If no selected LTX engine is complete, select an installed engine or use CPU 10 to prepare missing files and rerun ①.

**Edit or add cuts**　In Single, switch between I2V and FLF2V. For another take with the same timing, choose No audio guide under Vocal guide. The start and end times stay in place. You can audition the original mix and hear it in the saved MP4. The model receives no audio. Choose No audio for a silent clip with a duration in seconds. Supply an end image for FLF2V. Use + Add cut to make an alternate shot. Keep `progress/` and the media when moving projects.

**Multiple takes**　Choose 1–4 takes beside Generate. Seed −1 draws a random seed each time. A fixed seed increments by one. Stop after take finishes the current take. Batch runs each cut once.

**Optional vocal guide**　CPU 10 always includes the required vocal separation and upscale models. Use either feature on demand in 11. Choose a project in ② and click Separate vocals next to Guide in the header. The first run prepares the library. CPU separation runs once for the whole song and saves the result under `stems` in the project. The button becomes a menu with Mix (initial default) and Vocals. Projects with valid stems show the menu immediately. Each cut can inherit or override that choice. Previews and generation use the selected guide. Saved MP4s keep the mix. Silent cuts ignore the guide.

If the button says “Needs Demucs”, hover over it to see the required path. After adding the file, click ↻ next to the project name. Valid saved vocals work even without the model.

**Person reference**　For plans prepared with portrait support, each cut starts with its assigned image. Saved overrides take priority. Load original settings restores the planned selection. Supply missing planned images in Prep and update the project folder. To use a different portrait, select “Choose from computer…” under Person reference. Generator adds the image to `references/` and saves the selection in this cut’s draft.

**Language**　After starting ①, choose English or Japanese at the top right of the progress panel. The workspace in ② opens in that language and has its own switch.

**Upscale**　In ② choose Upscale, then Latest per cut (highest number, including inserts), All takes, or One take selected in Preview. Click the bottom action. LiveActionSR Quality (2×) gives a smoother finish in FHD (default, `FHD2`) or 720p (`720P`). EfRLFN (4×) retains more texture in FHD (`FHD`) or WQHD (`WQHD`). The two FHD versions are stored separately. Centered 16:9 outputs are 1280×720, 1920×1080 or 2560×1440. Portrait swaps the dimensions. Square keeps the full frame at 960, 1440 or 1920 pixels per side, respectively. Audio, frame count and 24 fps are retained. If LiveActionSR is unavailable, use EfRLFN or add quality.safetensors in CPU 10, finish saving and rerun ②. If EfRLFN is missing and the automatic 2 MB download fails, place [EfRLFN-4x-model.pt](https://drive.google.com/file/d/1vJgrsz62IAMeS9i2ChDhQGO6UO1ZUXhr/view) in `LTX25_Colab/models/upscale_models/` and retry.

Play results in Preview. Repeat the same selection after stopping to skip completed outputs tracked in `progress/upscale/`. Changed sources are reprocessed. Move aside any unrecognized output or confirm replacement under One take. Use Refresh videos after external edits. When both pending and missing counts reach zero, finish saving and download the selected output folder in `upscaled/`. Previously upscaled older takes remain there too.

New outputs add `UP_FHD2`, `UP_720P`, `UP_FHD` or `UP_WQHD` after the take number, as in `C013_T02_UP_FHD_LTX25_song_095_126-103_482.mp4`. The source name and trailing time range stay intact. Legacy outputs with the same name as the source still work. To replace one with a tagged output, enable overwrite under One take and run it again.

**Deleting takes**　After jobs and saves finish, select a cut and take in Preview and click Delete. Check the cut and filename in the dialog. The app keeps the last take and your draft. Deleting a take removes the selected MP4, its cached thumbnail and matching files under both new and legacy names directly in all four output folders in `upscaled/`. There is no in-app undo. Separate repair takes and dated trial outputs from notebook 12 remain. The highest remaining number becomes the latest take. Keep `progress/take-numbers.v1.json` to prevent number reuse. Use one runtime per project and avoid older writers.

**Changing features**　Finish all jobs and saves before rerunning ① followed by ②. This restarts the engine when needed and reuses verified files until the runtime is deleted. Reopening ② resets the paused queue. With both engines available, projects without a saved engine default open with LTX 2.3. In single-engine mode, inherited cuts use that engine for this session without changing the saved project default. Enable any explicitly requested engine or edit the cut.

If separate CPU and GPU runtimes are available, use CPU 10 to add missing models to the same Drive folder while GPU 11 is working. Leave active models in place. Use **Finish and save** in 10 and wait for confirmation. Keep 11 open. After its jobs and saves finish, rerun ① and ②. If new files are still syncing, wait briefly and retry ①.

**Restart ComfyUI**　In ②, Advanced and Monitor both restart ComfyUI with the current configuration. To enable added models, rerun ① and ②. Step ① automatically restarts ComfyUI when the configuration changes.

**Advanced**　While idle, choose Save and apply to save settings for all projects in `LTX25_Colab/settings/mv-clip.json`. Save after Reset to defaults as well. Defaults restart a previously used engine before FLF2V, request at least 4 GiB for VAE encoding and restart above 12 seconds including frame padding (adjustable from 1 to 30). These settings override older per-cut GPU memory choices. Video generation uses standard `VAEDecode` and ignores decoder preferences in older drafts. The first preview or generation decodes an MP3 to a temporary WAV.

Leave **Release memory after generation (/free)** off to reuse models. The legacy option can temporarily increase system RAM use. Single and Batch restart a stopped backend before generation. If a status check times out (default 30 seconds), the engine exits or a recognized CUDA memory or CPU/GPU device error occurs, Colab restarts ComfyUI and retries once with the original seed. Cancellation and save failures do not trigger another inference. If a job stalls or fails, choose Monitor → Save error report before restarting. The JSON includes exit information and the system-wide OOM kill count when available. Review it before sharing.
