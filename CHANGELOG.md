# MV Clip Workflow 変更履歴

バージョン番号は素材整理アプリ・プラグイン・Colabノートブックをまとめた配布パッケージのものです。同梱プラグインとLTX生成フォームには個別のバージョンがあります。各見出しのリンクから、その版の配布ZIPを取得できます。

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
