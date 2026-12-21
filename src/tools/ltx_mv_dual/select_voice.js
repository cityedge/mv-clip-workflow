let voiceInfo={status:'no_audio',default:'mix'};
const vocalsReady=()=>voiceInfo.status==='ready';
const guideFor=c=>{
  if(c?.audio_mode!=='file')return 'none';
  const value=hasScene()&&selected===c.id?$('voiceChoice').value:c.voice_choice;
  return resolve(value,voiceInfo.default);
};
const missingVoice=c=>guideFor(c)==='vocals'&&!vocalsReady();
function voiceOptions(){
  const opts=[['mix',t('原曲|Mix')],['vocals',t('ボーカル|Vocals')]];
  const choice=$('voiceChoice');
  options($('voiceDefault'),opts,voiceInfo.default);
  const active=opts.find(([key])=>key===voiceInfo.default)[1];
  options(choice,[['inherit',t('標準 · |Default · ')+active],...opts,
    ['unguided',t('音源参照なし|No audio guide')],['none',t('音源なし|No audio')]],choice.value||'inherit');
  choice.querySelector('[value="unguided"]').title=t('曲の区間と原曲を保ち、映像生成には音源を使いません。|Keep song timing and the mix without guiding the model with audio.');
  choice.querySelector('[value="none"]').title=t('長さを秒数で指定し、無音のMP4を保存します。|Set a duration in seconds and save a silent MP4.');
  const opt=choice.querySelector('[value="vocals"]');
  opt.disabled=!vocalsReady();
  if(!vocalsReady())opt.textContent+=t('（要分離）| (separate first)');
}
function voiceControls(){
  const voice=voiceInfo.status;
  const preparing=state.operation==='split_vocals'&&state.busy;
  const disabled=occupied()||!!batch||!folder;
  const ready=vocalsReady()&&!preparing;
  const needsModel=!voiceInfo.model&&!preparing&&(voice==='missing'||voice==='stale');
  const split=$('splitVocals'),standard=$('voiceDefault'),restore=$('restoreMix');
  split.hidden=ready;
  split.disabled=disabled||voice==='no_audio'||ready||needsModel;
  if(needsModel)split.dataset.reason=t('要Demucs|Needs Demucs');
  else delete split.dataset.reason;
  split.textContent=preparing?t('分離中…|Separating…'):
    voice==='stale'?t('ボーカル再分離|Separate again'):t('ボーカル分離|Separate vocals');
  split.title=!folder?t('作品を選択してください|Choose a project'):
    voice==='no_audio'?t('原曲がありません|No song available'):
    needsModel?t('Demucsモデルを次の場所に置き、作品一覧を更新してください。|Place the Demucs model here and refresh projects.')+'\n'+voiceInfo.model_path:
    t('全曲をCPUで分離し、作品のstemsに保存します。|Separate the entire song on CPU and save it in stems.');
  standard.hidden=!ready;
  standard.disabled=disabled||!ready;
  standard.title=t('歌唱ガイドの作品標準|Project vocal guide');
  // A replaced song can invalidate a previously selected vocal default.
  restore.hidden=ready||preparing||voice==='no_audio'||voiceInfo.default!=='vocals';
  restore.disabled=disabled||restore.hidden;
  $('voiceChoice').disabled=disabled||!hasScene();
  for(const opt of $('voiceChoice').options)opt.disabled=opt.value!=='none'&&(voice==='no_audio'||opt.value==='vocals'&&!ready);
  $('voiceChoice').title=t('「音源参照なし」は曲の区間と試聴、保存MP4の原曲を保ち、映像生成には音源を使いません。「音源なし」は長さを秒数で指定し、無音で保存します。|No audio guide keeps song timing, audition and the original mix in the MP4. The model receives no audio. No audio uses a duration in seconds and saves a silent MP4.');
  const vocal=guideFor(current())==='vocals';
  $('listen').textContent=vocal?t('ボーカル試聴|Hear vocals'):t('区間を試聴|Audio');
  if(vocal&&!vocalsReady())$('listen').disabled=true;
}
const setVoiceDefault=voice=>exclusive(async()=>{
  try{
    voiceInfo=await call('voice_default',{folder,voice});
    releaseAudio();
  }finally{voiceOptions();drawCuts();}
});
// A late audio download must not interrupt a newer preview or a different tab.
let auditionId=0;
function pauseAudition(){
  ++auditionId;
  $('audio').pause();
}
async function playAudition(clip,id){
  const current=()=>id===auditionId&&root.isConnected&&tab==='one'&&!session&&!finished;
  if(!clip?.files?.audio||!current())return;
  const data=await LTX25Download.create(call,()=>{}).fetch('audio',clip.id);
  if(!current())return;
  const audio=$('audio');
  audioUrl=URL.createObjectURL(data.blob);
  audio.src=audioUrl;audio.hidden=false;
  // Keep the player usable even if the browser blocks delayed automatic playback.
  void audio.play().catch(e=>{
    if(current()&&audio.src===audioUrl&&e.name!=='AbortError')
      notice(t('音声プレーヤーの再生ボタンを押してください。|Press Play on the audio player.'));
  });
}
$('audio').onplay=()=>{if(!$('audio').paused)viewer.pause();};
$('voiceDefault').onchange=()=>setVoiceDefault($('voiceDefault').value);
$('restoreMix').onclick=()=>setVoiceDefault('mix');
$('splitVocals').onclick=()=>exclusive(async()=>{
  await saveDraft();
  viewer.pause();releaseAudio();
  if(!await dispatch('split_vocals',{folder}))return;
  await listCuts();
  if(vocalsReady())notice(t('分離完了。上部の「歌唱」で原曲かボーカルを選べます。|Vocals ready. Choose Mix or Vocals under Guide above.'));
});
