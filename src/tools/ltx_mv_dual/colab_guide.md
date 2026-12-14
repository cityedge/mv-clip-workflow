初回は **#01 と #03 の両方** でモデルを同じ `マイドライブ/LTX25_Colab/models/` に保存します。すでに両版で生成できていれば再取得は不要です。片方だけ使うときは #02（2.5）または #04（2.3）を使用できます。

1. MV Clip Prep で整理した作品フォルダーを `マイドライブ/LTX25_Colab/` に置きます。同じ作品の生成は1つのランタイムで行います。
2. ①の高速読み込みは標準オンです。Drive 接続後に同じアカウントで追加認証すると、環境構築と並行して両版の11ファイル（合計約80.4 GB）を一時ディスクへ転送します。空き容量には別途12 GiBの余裕を確保します。追加認証や転送に失敗した場合、検査済みの種類だけを一時ディスクから、残りを Drive から読み込みます。オフなら追加認証はありません。
3. ②で作品を選び、上段の標準エンジン（初期値 2.5）を指定します。下段で「標準に従う」または個別のモデルを選択します。指定は適用中のカットに保存されます。上段の「作品の標準生成方式」は初期値が8＋3です。下段の「このカットの生成方式」で「標準に従う」、8＋3、フル8を選びます。明示した方式は作品の標準を変えても固定されます。未設定と「元の設定をロード」は作品の標準に従います。旧版の下書きでは8＋3を標準に従う設定、フル8を個別指定として扱います。同梱の02・04で通常の編集をしてもエンジンの個別指定を保持します。古い版での上書きは避けてください。
4. 上段の生成先は `作品/renders/`、記録先は `作品/progress/` です。テイク番号と生成済み判定は両版共通です。テイクを比較するには単発生成か「生成済みも再生成」を使います。下段の「動画を生成」は `output/` に一式を保存します。
5. バッチは選択位置からカット順に処理します。「末尾で先頭に戻る」をオンにすると、選択位置より前も一度だけ確認します。「生成済みも再生成」をオンにすると、生成済みのカットも含めて新しいテイクを保存します。既存のMP4は残ります。両方オンでも各カットは1回までです。設定を選ぶだけではモデルを読み込みません。別モデルで生成するときは専用 ComfyUI を再起動します。12秒超の再起動と重なっても1回です。Drive 接続と一時ディスクは維持します。

上段の「生成済みクリップをプレビュー」で両モデルの全テイクを選べます。本編の連続再生は各カットの最新テイクを使います。「動画一覧を更新」で新しい動画を反映します。生成中は先読みを休止します。

Prepare both sets with #01 and #03 under the same My Drive/LTX25_Colab/models/ folder. Existing installations can be reused. For one model only, use #02 or #04. Upload the prepared project folder to My Drive/LTX25_Colab/ and use one runtime per project.

Open “Preview rendered clips” to compare takes from both models or play the latest take of each main cut in sequence. Refresh videos to include new files. Prefetch pauses during generation.

Fast loading defaults to on. Authorize the same account again to stage 11 files (~80.4 GB plus a 12 GiB reserve) while installing. Verified categories stay local and remaining categories use Drive directly. Turn fast loading off to skip extra authorization.

Select a project default (initially 2.5), then apply a cut and optionally override its engine. Set the project default method above (initially 8 + 3). Below, choose Use default, 8 + 3 or Full 8 for the applied cut. Explicit choices stay fixed when the default changes. Unset cuts and Load original settings follow the project default. Legacy 8 + 3 drafts inherit the default. Legacy Full 8 drafts stay fixed. The included 02 and 04 keep engine overrides on ordinary draft saves. Older notebooks may discard them. MV clips use renders/ and shared progress/ records. The lower button saves manual packages under output/. Generate one clip to compare takes. Enable “Wrap to start” to include earlier cuts once. “Regenerate completed cuts” includes existing takes and saves new MP4s without overwriting previous files. Each ready cut runs at most once per batch. Switching at generation time restarts the private ComfyUI process once, including for long clips. The GPU session and staged files remain available.
