# MV Clip Workflow v1.4.0 技術ノート

[利用ガイド](https://cityedge.github.io/mv-clip-workflow/manual.html) · [変更履歴](CHANGELOG.md) · [v0.7.0の技術ノート](https://github.com/cityedge/mv-clip-workflow/blob/v0.7.0/TECHNICAL_NOTES.md)

## 企画と素材の受け渡し

プラグインは人が読む `mv-production-plan.md`、Prep用の `mv-video-plan.json`、編集用の `jizura.srt` を作成します。画像生成後は完成ZIP内の更新済みJSONを優先します。企画JSONは同梱の[スキーマ](src/.agents/skills/plan-colab-mv/references/video-plan.schema.json)と[検査スクリプト](src/.agents/skills/plan-colab-mv/scripts/validate_video_plan.py)で確認します。

| 企画例 | Prepが作る project.json | 人物参照 |
| --- | --- | --- |
| [mv-video-plan/1](docs/examples/mv-video-plan.example.json) | `mv-colab-project/1` | カットに `reference_image` を含めない |
| [mv-video-plan/2](docs/examples/mv-video-plan.reference.example.json) | `mv-colab-project/2` | 全カットに `reference_image` を置き、参照素材IDまたは `null` を指定 |

本編は曲頭から曲末までを時刻順につなぎ、任意配置のカットインは本編の後に置きます。I2Vには開始画像、FLF2Vには開始・終了画像が必要です。人物参照は別の素材で、複数カットから共有できます。エンジンに依存する `pic1` は企画の英語プロンプトに含めず、生成側で扱います。

## 作品の配置

PrepはブラウザーのFile System Access APIで選択フォルダーを検索し、重複候補を表示します。素材をコピーして照合し、`project.json` を書き込んでから元のファイルを削除します。失敗時は `move-journal.json` を残して同じフォルダーで再試行します。[照合と移動の実装](src/mv_clip_prep/files.js) · [形式の検査](src/mv_clip_prep/contract.js)

```text
LTX25_Colab/
  models/
  作品名/
    project.json
    audio/
    images/
    references/
    renders/
    progress/
    snapshots/
    replacements/
    stems/
    upscaled/FHD2/
    upscaled/720P/
    upscaled/FHD/
    upscaled/WQHD/
```

機能に応じてフォルダーが追加されます。Windows版では作品または親フォルダーを開きます。モデルの配置は別ZIPの `MODEL_LIST.md` を参照してください。

## 実行環境と生成

- 01はCPUでDriveに接続し、選んだモデルの不足分を取得します。LTX-2.5の取得時には画面の案内に従って認証します。モデル本体は配布ZIPに含めません。
- 02は選択した機能を準備します。高速読み込み時は一時ディスクにモデルを転送し、転送できない組はDriveから読み込みます。保存を確定してからランタイムを削除します。
- LTX-2.5の人物参照はMSR、LTX-2.3はBest Face IDを使います。カットごとにエンジンと生成方式の標準値を継承するか、個別の指定を保存できます。
- 分離ボーカルは歌唱ガイドです。原曲付きのカットでは原曲を出力音声に使います。顔補修は選択テイクを残し、新しいテイクを作ります。
- 「今すぐ中止」は対象ジョブだけに `POST /api/jobs/{job_id}/cancel` を送ります。停止が遅れた場合、Colabは専用エンジンを停止できます。Windows版は外部のComfyUIプロセスを終了しません。

## プレビュー、保存、再開

「1カット」ではプレビュー位置が水色の枠と再生成対象に反映されます。編集中の内容はカットを開くまで維持されます。単体・全編の再生成には対象の現在の設定が使われます。バッチは選択位置から順に処理し、折り返しと生成済みの再生成を選べます。

生成したMP4は `renders/` 直下に保存されます。例は `C013_T02_LTX25_song_095_126-103_482.mp4` です。発行済み番号は `progress/take-numbers.v1.json` で管理します。残っている最大番号が最新テイクです。`progress/` には下書きや画像割当も含まれるので、作品のバックアップ時に残してください。

## v1.4.0 の出力と終了操作

「音源参照なし」は曲の開始・終了時刻を保ち、音声を映像生成の条件から外します。保存時には該当区間の原曲を入れます。「音源なし」は秒数指定で、MP4に原曲は付きません。

アップスケールは最新テイク一式、全テイク、個別テイクを選べます。同一テイクで2種類のFHDを比較できるよう、従来の出力IDを保ち、LiveActionSRに別のIDを割り当てました。

| モデル | 横長 | 正方形の一辺 | 出力フォルダー | テイク番号の直後 |
| --- | --- | --- | --- | --- |
| LiveActionSR Quality 2× | 1920×1080 | 1440 | `upscaled/FHD2/` | `UP_FHD2` |
| LiveActionSR Quality 2× | 1280×720 | 960 | `upscaled/720P/` | `UP_720P` |
| EfRLFN 4× | 1920×1080 | 1440 | `upscaled/FHD/` | `UP_FHD` |
| EfRLFN 4× | 2560×1440 | 1920 | `upscaled/WQHD/` | `UP_WQHD` |

縦長は縦横を入れ替えます。出力ごとに `progress/upscale/<出力ID>.json` と元動画・出力・モデル・処理方式を照合し、処理済みをスキップします。テイク削除時の対象には対応する4種類の出力も含みます。[処理履歴と保存](src/tools/ltx_mv_dual/select_upscale.py)

01で追加する [LiveActionSR Quality](https://huggingface.co/PianoNic/LiveActionSR-2x) は `models/upscale_models/quality.safetensors` です。[固定した版とSHA-256](src/tools/ltx_mv_dual/upscale_profiles.py)を確認し、未配置や不一致ならLiveActionSRの選択を無効にします。EfRLFNは引き続き使えます。

Windows版の「アプリの終了」は生成・保存中の終了を防ぎます。「解放して終了」では接続先のComfyUIのキューが空であることを確認してから `/free` を呼びます。解放に失敗した場合は再試行または「解放せず終了」を選べます。停止するのはGeneratorのHTTPサーバーです。

## v1.3.0 のカット変更と複数テイク

- [カット設定](src/tools/ltx_mv_dual/select_cuts.py)は元の `project.json` を保持し、`progress/<カットID>.draft.json` に生成モードと音源の有無を保存します。`input_version: 1` の下書きから個別指定を読みます。I2Vに戻したときは終了画像の指定を保持し、生成には使いません。
- 生成済み判定では、企画のカット情報と関連素材の登録情報から作った識別値、使用画像の割り当て、素材サイズの変化、モード、音源の有無、保存先の有無を確認します。Prepで素材名やパスが変わると、画像の内容が同じでも未生成に戻ることがあります。保存済みのMP4は残ります。
- 追加カットは `progress/extra-cuts.v1.json` で初期設定と通し番号を管理し、企画の検証後に一覧へ加えます。追加カットの削除後も番号は再利用しません。全編プレビューは企画の本編だけを対象にします。
- [連続生成](src/tools/ltx_mv_dual/workspace.js)では、対象カットの設定を確定し、1テイクの保存を確認してから次を送信します。回数は実行開始時に1回に戻ります。元のSeedは変更せず、各テイクに実際の値を記録します。固定Seedの最終値が9007199254740991を超える場合は開始しません。停止後の残り回数はバッチの再開対象に含めません。
- 02の精密計測ではOS全体のメモリ・I/O待ち時間（PSI）やページ回収、スワップの増分を記録します。1秒以上の計測間隔を長い順に最大10件表示します。OS全体の値だけで原因のプロセスは特定できません。

## v1.2.1 のタイムアウト復旧と作品標準

- ComfyUIの処理状況を確認する際の待ち時間は初期値30秒（5〜120秒）。通信が一時的に切れても同じ時間枠で確認します。履歴が空でも正常な応答が届けば待機を続けます。進捗表示用のWebSocketが切れただけでは再生成しません。旧設定の `history_retries` は読み込み時に無視します。[応答監視](src/tools/ltx_mv_dual/select_monitor.py)
- Colabの動画生成中に応答がタイムアウトした場合は、Generatorが専用プロセスを停止しても手動中止と区別し、ComfyUIを再起動します。同じ設定とSeedでの再生成はプロセス終了・対象GPUエラーと合わせて1回までです。再試行もタイムアウトした場合はエンジンだけを復旧します。手動中止、保存失敗、顔補修、Windowsの外部サーバーはタイムアウトによる自動再生成の対象外です。[復旧処理](src/tools/ltx_mv_dual/select_policy.py)
- 両エンジンが利用でき、作品IDに対応する `progress/engine.default.json` の設定がなければ、LTX 2.3を使います。単独起動時はそのエンジンを今回の標準とし、保存済みの作品標準を変更しません。[作品標準の読み込み](src/tools/ltx_mv_dual/dual_engine.py)

## v1.2.0 の人物参照と連続生成

- LTX 2.5の人物参照（MSR V2）では「カット詳細」のMSR前フレーム数を優先し、未指定なら「詳細設定」の値を使います。範囲は0～24F、初期値は12Fです。通常の前フレーム数には加算しません。保存する映像の尺と音声区間は維持します。[MSR設定](src/tools/ltx_mv_dual/select_msr.js)
- Colabでは、モデル解放時にシステムRAMの使用量が急増することがあるため、通常生成後の `/free` を初期設定でオフにしました。長尺などの再起動条件は維持します。Windows版では外部ComfyUIの自動再起動を行いません。[生成時の制御](src/tools/ltx_mv_dual/select_policy.py)
- 進捗の接続が切れても、同じジョブの結果を確認します。v1.2.0の再接続回数設定はv1.2.1で廃止しました。Colabの推論中にプロセスが終了したときの再生成は、対象GPUエラーと合わせて最大1回です。
- 「実行状況」の[エラー報告](src/tools/ltx_mv_dual/select_monitor.py)は回復済みのGPUメモリ確保警告をエラーと区別します。Colabで記録するOOMキル回数はOS全体の累計です。カット間や終了後も調べる場合は02末尾の[精密計測](src/tools/ltx_mv_dual/select_probe.py)を使います。

## v1.1.0 の静止画とテイク記録

- 「静止画」は `images/`、`references/`、`replacements/`、`snapshots/` の直下を12件ずつ表示します。画像は表示時に縮小し、選択画面では6件ずつ表示します。
- 開始・終了画像の変更はカットと役割ごとに相対パスを `progress/input-images.v1.json` に保存します。作品内の画像は直接参照します。PCから取り込んだ画像は `replacements/` に残り、元画像に戻した後も選び直せます。[画像の保存と参照](src/tools/ltx_mv_dual/select_images.py)
- 人物参照と顔補修の作品内画像は `references/` にコピーし、同じ内容のファイルは再利用します。BMPはPNGに変換します。通常生成と顔補修の選択は独立しています。
- 新しい通常テイクには `progress/take-<MP4ファイル名のSHA-256>.json` が付きます。入力の縮小画像と生成設定を記録します。過去のテイクは保存済みの記録から確認できる項目を表示します。[テイク記録](src/tools/ltx_mv_dual/select_takes.py)
- Windows版は接続中のComfyUIの `/internal/logs/raw` を利用し、404の場合は `/internal/logs` を試します。診断ファイルにはログの抜粋も入ります。共有前に個人情報などが残っていないか確認してください。

## 独立リポジトリからのビルド

Python 3.10以上とPyYAMLを用意し、リポジトリ直下で実行します。配布物の作成に実際のモデルやGPUは不要です。

```sh
python -B src/tools/mv_clip_workflow/build_release.py
```

`output/mv-clip-workflow/` に標準版・Windows版のZIPとSHA-256一覧ができます。Pagesの `docs/` も更新する場合は代わりに `python -B src/tools/mv_clip_workflow/publish_site.py` を実行します。Pages用ガイドには両ZIPと旧版へのリンクが加わります。公開先は `main` の `/docs` です。

## English

The standard kit includes the plugin, Prep, both notebooks, examples and the bilingual manual. The separate Windows ZIP contains Generator and its setup files. Use the same project layout and keep `progress/` alongside `renders/`. See the [English guide](https://cityedge.github.io/mv-clip-workflow/manual.html#en) for setup, troubleshooting and model sources.
