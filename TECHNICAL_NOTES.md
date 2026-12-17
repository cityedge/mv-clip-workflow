# MV Clip Workflow v1.0.0 技術ノート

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

アップスケールは最新テイク一式、全テイク、個別テイクを選べます。FHD出力の例は `upscaled/FHD/C013_T02_UP_FHD_LTX25_song_095_126-103_482.mp4` です。WQHDは `UP_WQHD` です。`progress/upscale/` を照合して処理済みの出力をスキップします。

## 独立リポジトリからのビルド

Python 3.10以上とPyYAMLを用意し、リポジトリ直下で実行します。配布物の作成に実際のモデルやGPUは不要です。

```sh
python -B src/tools/mv_clip_workflow/build_release.py
```

`output/mv-clip-workflow/` に標準版・Windows版のZIPとSHA-256一覧ができます。Pagesの `docs/` も更新する場合は代わりに `python -B src/tools/mv_clip_workflow/publish_site.py` を実行します。Pages用ガイドには両ZIPと旧版へのリンクが加わります。公開先は `main` の `/docs` です。

## English

The standard kit includes the plugin, Prep, both notebooks, examples and the bilingual manual. The separate Windows ZIP contains Generator and its setup files. Use the same project layout and keep `progress/` alongside `renders/`. See the [English guide](https://cityedge.github.io/mv-clip-workflow/manual.html#en) for setup, troubleshooting and model sources.
