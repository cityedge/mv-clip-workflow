  // Injected inside the existing form closure: one form and one engine, no media preload.
  let mvContext = null, mvCuts = [], mvRequest = false;
  let mvBatch = null;
  Object.assign(text.ja,{intro:'24 fps · 8＋3 / フル8 · MV Clip Workflow v__MV_VERSION__',
    method:'生成方式',standard:'8＋3（標準・2パス）',full8:'フル8（F8・1パス）',
    methodHelp:'フル8は最終解像度で生成するため、時間がかかります。方式の変更は適用中のカットに保存されます。'});
  Object.assign(text.en,{intro:'24 fps · 8 + 3 / Full 8 · MV Clip Workflow v__MV_VERSION__',
    method:'Generation method',standard:'8 + 3 (default, two passes)',full8:'Full 8 (F8, one pass)',
    methodHelp:'Full 8 samples at output resolution and takes longer. Changes are saved to the applied cut.'});
  const batchButtons = [...root.querySelectorAll('[data-mv-count]')];
  text.ja.mvWrap='末尾まで進んだら先頭に戻って未生成を探す';
  text.en.mvWrap='Wrap to the beginning to find remaining cuts';
  Object.assign(text.ja,{mvFive:'未生成を5件',mvTen:'未生成を10件',mvAll:'未生成を全件',mvDrain:'このカットが終わったら停止',mvStopping:'停止予約済み',mvSavedCount:'保存済み',mvStopped:'停止',mvBatchError:'バッチを停止しました'});
  Object.assign(text.en,{mvFive:'Generate 5 pending',mvTen:'Generate 10 pending',mvAll:'Generate all pending',mvDrain:'Stop after current cut',mvStopping:'Stop requested',mvSavedCount:'Saved',mvStopped:'Stopped',mvBatchError:'Batch stopped'});
  Object.assign(text.ja,{mvHeading:'MVクリップ生成フォーム',mvHelp:'作品フォルダーをマイドライブ / LTX25_Colab に置き、「一覧を更新」を押してください。カットを適用し、「MVクリップを生成」を押すと renders にMP4を保存します。',mvProject:'作品',mvRefresh:'一覧を更新',mvCut:'カット（準備状況）',mvApply:'このカットを適用',mvNext:'次の未生成カット',mvManual:'カットの適用を解除',mvFinishNote:'作業終了時は「Drive保存を確定して終了」の完了を待ち、Colabの「ランタイム → ランタイムを接続解除して削除」を実行してください。',mvSelected:'適用中：',mvManualNow:'手動入力：通常の output フォルダーへ保存します。',mvReady:'準備済み',mvMissing:'素材不足',mvDone:'生成済み',mvNoNext:'未生成で準備済みのカットはありません。',mvChoose:'作品とカットを選択してください。'});
  Object.assign(text.en,{mvHeading:'MV Clip Generation Form',mvHelp:'Upload your MV folder to My Drive / LTX25_Colab, then refresh the list. Apply a cut and press Generate MV clip to save an MP4 in renders.',mvProject:'Project',mvRefresh:'Refresh list',mvCut:'Cut (readiness)',mvApply:'Apply this cut',mvNext:'Next ungenerated cut',mvManual:'Unapply cut',mvFinishNote:'When finished, wait for “Finish and save to Drive” to complete, then choose Runtime → Disconnect and delete runtime in Colab.',mvSelected:'Applied: ',mvManualNow:'Manual input: saves to the usual output folder.',mvReady:'Ready',mvMissing:'Missing media',mvDone:'Generated',mvNoNext:'No ready, ungenerated cuts remain.',mvChoose:'Select a project and cut.'});
  Object.assign(text.ja,{mvReset:'元の設定をロード',mvRestored:'元の企画設定を読み込みました。'});
  Object.assign(text.en,{mvReset:'Load original settings',mvRestored:'Original cut settings loaded.'});
  const mt=k=>text[language][k];
  Object.assign(text.ja,{mvGenerate:'MVクリップを生成',mvRetry:'Drive保存を再試行'});
  Object.assign(text.en,{mvGenerate:'Generate MV clip',mvRetry:'Retry Drive save'});
  const mvPhases = {
    sending:['受付中','Starting'], preparing:['準備中','Preparing'], restarting:['準備中','Preparing'],
    generating:['生成中','Generating'], saving:['保存中','Saving'], complete:['保存済み','Saved'],
    localError:['エラー','Error'], error:['エラー','Error'], cancelled:['中止','Cancelled'], save_failed:['保存失敗','Save failed']
  };
  let mvPhase='', mvDetail='';
  function mvSetNotice(phase,detail=''){
    mvPhase=phase; mvDetail=detail;
    const suffix=mvPhases[phase]?.[language==='ja'?0:1];
    $('mvGenerate').textContent=mt('mvGenerate')+(suffix?' · '+suffix:'');
    $('mvGenerate').title=detail;
  }
  function mvProgress(state){
    if(mvContext && state.mv_cut_id===mvContext.cut_id && mvPhase!=='localError'){
      mvSetNotice(state.phase,state.error||'');
    } else if(!state.mv_cut_id && !['error','localError'].includes(mvPhase)) mvSetNotice('');
  }
  function mvRender(){
    mvSetNotice(mvPhase,mvDetail);
    const selected=$('mvCut').value;$('mvCut').replaceChildren(new Option('—',''));
    for(const c of mvCuts){const label=`${c.id} · ${c.section} · ${c.seconds}s · ${c.mode.toUpperCase()} · ${mt(!c.ready?'mvMissing':c.completed?'mvDone':'mvReady')}`;const o=new Option(label,c.id);o.disabled=!c.ready;$('mvCut').add(o);}
    if(mvCuts.some(c=>c.id===selected))$('mvCut').value=selected;
    $('mvCurrent').textContent=mvContext?mt('mvSelected')+mvContext.folder+' / '+mvContext.cut_id:mt('mvManualNow');
  }
  async function mvDraft(){if(mvContext)await call('mv_draft',values());}
  for(const id of ['standard','full8']) $(id).onchange=()=>{
    invalidatePreview();
    if(mvContext)void mvRun(mvDraft);
  };
  async function mvList(){
    const folder=$('mvProject').value;
    mvCuts=folder?(await call('mv_cuts',{folder})).cuts:[];
    mvRender();
  }
  async function mvRun(fn){
    if(mvRequest||busy||requesting||uploading||downloading||finished)return;
    mvRequest=true;requesting=true;disable(false);$('mvMessage').textContent='';
    try{await fn();}catch(e){$('mvMessage').textContent=e.message;}
    finally{mvRequest=false;requesting=false;disable(false);}
  }
  async function mvApply(cutId,reset=false){
    const folder=$('mvProject').value;if(!folder||!cutId)throw new Error(mt('mvChoose'));
    if (!reset || mvContext?.folder !== folder || mvContext.cut_id !== cutId) await mvDraft();
    const v=await call(reset?'mv_reset_scene':'mv_scene',{folder,cut_id:cutId});
    // Fetch/validate before changing any current input. Never apply fields piecemeal over RPC.
    invalidateAudio();invalidatePreview();
    mode=v.mode;audioMode=v.audio_mode;
    for(const e of root.querySelectorAll('[name="ltx25-mode"]'))e.checked=e.value===mode;
    for(const e of root.querySelectorAll('[name="ltx25-audio-mode"]'))e.checked=e.value===audioMode;
    for(const key of ['image','audio','start','end','seconds','shape','fit','seed','title'])$(key).value=v[key];
    $('endImage').value=v.end_image;
    for(const [key,id]of [['long_mode','longMode'],['auto_name','autoName'],['tiled','tiled'],['guide_memory','guideMemory']])if(key in v)$(id).checked=v[key];
    // Always assign a method, including for old drafts and automatic batch navigation.
    $(v.method==='full8'?'full8':'standard').checked=true;
    mvContext=v.mv_context;mvSetNotice('');renderMode();$('prompt').value=v.prompt;prompts[promptKey]=v.prompt;
    $('mvCut').value=cutId;mvRender();renderRange();
    // Only the selected images get thumbnails. No all-scene image/audio/video loading.
    for(const k of ['image','endImage']){clearThumbnail(k);if($(k).value)inspectImage(k);}
    if(audioMode==='file')await inspectAudio();
    const c=mvCuts.find(c=>c.id===cutId);
    $('mvMessage').textContent=[reset?mt('mvRestored'):'',c?.last_output].filter(Boolean).join('\n');
  }
  $('mvRefresh').onclick=()=>mvRun(async()=>{
    await mvDraft();const current=$('mvProject').value,projects=await call('mv_projects');
    $('mvProject').replaceChildren(new Option('—',''));
    for(const p of projects){const o=new Option(p.title+(p.error?' · '+p.error:''),p.folder);o.disabled=!!p.error;$('mvProject').add(o);}
    if(projects.some(p=>p.folder===current&&!p.error))$('mvProject').value=current;
    await mvList();
  });
  $('mvProject').onchange=()=>mvRun(async()=>{await mvDraft();await mvList();});
  $('mvApply').onclick=()=>mvRun(()=>mvApply($('mvCut').value));
  $('mvCut').addEventListener('change',()=>disable(busy));
  $('mvReset').onclick=()=>mvRun(()=>mvApply($('mvCut').value,true));
  $('mvNext').onclick=()=>mvRun(async()=>{
    await mvList();const i=mvCuts.findIndex(c=>c.id===mvContext?.cut_id);
    const ordered=[...mvCuts.slice(i+1),...mvCuts.slice(0,i+1)],c=ordered.find(c=>c.ready&&!c.completed);
    if(c)await mvApply(c.id);else $('mvMessage').textContent=mt('mvNoNext');
  });
  $('mvGenerate').onclick = () => {
    if (!mvContext) return;
    mvSetNotice('sending');
    void start('mv_generate');
  };
  $('mvManual').onclick=()=>mvRun(async()=>{await mvDraft();mvContext=null;mvSetNotice('');mvRender();});
  function batchNotice(batch, note=''){
    $('mvBatchInfo').textContent=[mt('mvSavedCount')+' '+batch.saved+'/'+batch.total,batch.cut,note].filter(Boolean).join(' · ');
  }
  function stopAfterCut(){
    if(!mvBatch)return;
    mvBatch.stop=true;
    batchNotice(mvBatch,mt('mvStopping'));
    disable(busy);
  }
  $('mvDrain').onclick=stopAfterCut;
  $('cancel').addEventListener('click',stopAfterCut);
  async function generatePending(limit){
    if(mvBatch||requesting||busy||finished)return;
    const first=$('mvCut').value, folder=$('mvProject').value;
    const batch=mvBatch={stop:false,saved:0,total:0,cut:''};
    disable(busy);
    try{
      await mvList();
      const index=mvCuts.findIndex(c=>c.id===first);
      if(index<0)throw new Error(mt('mvChoose'));
      const ordered=mvCuts.slice(index);
      if($('mvWrap').checked)ordered.push(...mvCuts.slice(0,index));
      const queue=ordered.filter(c=>c.ready&&!c.completed).slice(0,limit);
      batch.total=queue.length;
      for(const c of queue){
        if(batch.stop||!root.isConnected)break;
        batch.cut=c.id;batchNotice(batch);
        if(mvContext?.folder!==folder||mvContext.cut_id!==c.id)await mvApply(c.id);
        if(batch.stop||!root.isConnected)break;
        mvSetNotice('sending');
        if(!await start('mv_generate')){
          if(batch.stop)break;
          throw new Error(mvDetail||mt('mvBatchError'));
        }
        // Read a fresh status after dispatch: lastState may still describe an earlier take.
        let state;
        do{
          if(!root.isConnected)return;
          state=await call('status');
          if(state.mv_cut_id!==c.id)throw new Error(mt('mvBatchError'));
          if(state.busy)await new Promise(resolve=>setTimeout(resolve,1800));
        }while(state.busy);
        disable(false);
        if(state.phase!=='complete'||!state.result?.video_saved)throw new Error(state.error||state.message||state.phase);
        batch.saved++;
      }
      await mvList();
      batch.cut='';
      batchNotice(batch,batch.stop?mt('mvStopped'):queue.length?'':mt('mvNoNext'));
    }catch(error){batchNotice(batch,mt('mvBatchError')+' · '+error.message);}
    finally{mvBatch=null;disable(busy);}
  }
  for(const button of batchButtons)button.onclick=()=>generatePending(button.dataset.mvCount==='all'?Infinity:Number(button.dataset.mvCount));
  $('language').addEventListener('change',mvRender);
  mvRender();
