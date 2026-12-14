Object.assign(text.ja, {
  intro:'MV Clip Workflow #05 v__MV_VERSION__ · LTX 2.5 / 2.3 · 24 fps · 8＋3 / フル8',
  engineDefault:'作品の標準エンジン', engineChoice:'このカットのエンジン',
  engineHelp:'個別指定は適用中のカットに保存されます。前回と違うエンジンで生成するときだけ、切り替えのためにComfyUIを再起動します。バッチはカット順です。'
});
Object.assign(text.en, {
  intro:'MV Clip Workflow #05 v__MV_VERSION__ · LTX 2.5 / 2.3 · 24 fps · 8 + 3 / Full 8',
  engineDefault:'Project default engine', engineChoice:'Engine for this cut',
  engineHelp:'Overrides are saved per applied cut. Switching engines restarts ComfyUI at generation time. Batches follow cut order.'
});
mvRender();
