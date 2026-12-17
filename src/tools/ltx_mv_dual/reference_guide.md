**試験版の準備**　01・03に加え、06で追加ファイルを保存します。通常版05とは別の新しいGPUランタイムで実行してください。テストには作品のコピーを使うと、普段の下書きや進捗を分けておけます。

1. 作品内の `project.json` と同じ階層に `references` フォルダーを作り、正面から顔が大きく写った一人の写真を入れます。PNG、JPEG、WebPが使えます。企画JSONの変更は不要です。
2. 「このカットを適用」→「人物参照」で画像を選ぶとオンになります。オン・オフと画像はエンジン共通、強度はエンジン別です。カットごとに下書きに保存します。未設定のカットと「元の設定をロード」ではオフです。参照ファイルが見つからなければ再選択するかオフにしてください。
3. 2.5 は MSR V2（第1パス0.4、第2パス0.6）です。文に `pic1` がない場合は生成時に主役の指定を補います。フル8では第1パスだけ使用します。2.3 は Best Face ID（LoRA 0.8、参照1.0）です。参照強度1.0でも有効です。手書きの `pic1` は自動削除しません。
4. 比較する場合は同じSeedでオフとオンを単発生成してください。上段の保存先は通常版と共通です。下段の手動ZIPには使用した顔写真も含まれます。通常版05には人物参照の設定がなく、同じ下書きを上書きすると失われることがあります。

**Trial setup**　Complete 06 as well as 01 and 03. Start a fresh GPU runtime. A project copy keeps trial drafts and results separate. Place individual front portraits (PNG/JPEG/WebP) in `references/` beside `project.json`. Apply a cut and choose a portrait to enable the feature. The file and switch are shared across engines for that cut. Strengths are saved separately. New cuts and Load original settings start with references off.

MSR V2 uses 0.4 / 0.6 (first pass only for Full 8) and adds a pic1 instruction at generation time when absent. Best Face ID uses LoRA 0.8 and guidance 1.0. Compare single takes using the same seed. Manual ZIPs include the reference image. Using 05 on the same project may overwrite trial drafts.

### 通常の操作 / Standard workflow
