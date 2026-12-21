const upscale=(()=>{
  const quality=$('srQuality'),scope=$('srScope'),force=$('srForce'),list=$('srList');
  const run=$('run'),watch=$('srWatch');
  const models=session11.srModels;
  const sizes={FHD2:[1920,1080,1440],'720P':[1280,720,960],FHD:[1920,1080,1440],WQHD:[2560,1440,1920]};
  for(const opt of quality.options){
    opt.disabled=!models[opt.dataset.model];
    opt.dataset.label=opt.textContent;
  }
  quality.value=models.live?'FHD2':'FHD';
  function outputInfo(){
    const [w,h,side]=sizes[quality.value];
    for(const opt of quality.options){
      const label=opt.dataset.label+(opt.disabled?t('（未配置）| (missing)'):'');
      if(opt.textContent!==label)opt.textContent=label;
    }
    const engine=quality.selectedOptions[0].dataset.model==='live'?'LiveActionSR Quality 2×':'EfRLFN 4×';
    $('srDimensions').textContent=engine+' · '+w+'×'+h+' / '+h+'×'+w+' · '+t('正方形 |Square ')+side+'×'+side;
    const missing=$('srMissing');
    missing.hidden=models.live&&models.ef;
    if(!missing.hidden){
      const names=[!models.live&&'LiveActionSR',!models.ef&&'EfRLFN'].filter(Boolean).join(' / ');
      missing.textContent=names+(session11.managedBackend?
        t(' の追加はCPU版10で取得後、②を再実行してください。| · Download in CPU 10, then rerun ②.'):
        t(' は環境チェックで配置先を確認し、追加後に再接続してください。| · Check setup for the path, then reconnect.'));
    }
  }
  let generation=0,scan=null,reading=false,problem='',shown='',signature='',job=null,fetching=false;
  const params=()=>({folder,quality:quality.value});
  const selectedRow=()=>scan?.rows.find(r=>r.name===$('rvTake').value&&r.cut===$('rvCut').value);
  const targets=()=>scope.value==='one'?[selectedRow()].filter(Boolean):
    (scan?.rows||[]).filter(r=>scope.value==='all'||r.latest);
  function selectOne(){
    scope.value='one';
    force.checked=false;
    list.scrollTop=0;
  }
  function invalidate(){
    generation++;scan=null;problem=signature=shown='';reading=false;force.checked=false;
  }
  async function read(){
    const n=++generation;
    reading=true;
    try{
      const data=await call('upscale_list',params());
      if(n===generation)scan=data;
    }catch(e){if(n===generation)problem=e.message;}
    finally{if(n===generation){reading=false;controls();}}
  }
  function paint(rows,active,blocked){
    const key=JSON.stringify([root.lang,scan?.key,scope.value,shown,active,blocked,force.checked,state.upscale_done]);
    if(signature===key)return;
    signature=key;
    const top=list.scrollTop;
    list.replaceChildren();
    for(const r of rows){
      const b=text('button','');
      b.type='button';b.title=r.name;b.disabled=blocked;
      b.setAttribute('aria-current',String(r.name===shown));
      b.append(text('span',r.cut+' · '+takeId(r)+'　'+r.name));
      const live=r.name===active;
      const done=r.ready||job?.queue.slice(0,job.saved).includes(r);
      const status=live?t('処理中|Running'):done&&(!force.checked||job)?t('処理済み|Ready'):
        force.checked?t('上書き|Replace'):r.conflict?t('要確認|Review'):r.dest?t('更新|Update'):t('未処理|Pending');
      b.append(text('b',status,live||done?'':r.conflict?'warn':'pending'));
      b.classList.toggle('active',live);
      b.onclick=()=>viewer.align(r.cut,r.name);
      list.append(b);
    }
    const item=list.querySelector('.active');
    list.scrollTop=item?item.offsetTop-list.offsetTop-45:top;
  }
  function sync(file,listing,loading,playingName,paused,sequence){
    watch.hidden=tab!=='upscale'||session;
    if(watch.hidden)return;
    outputInfo();
    const blocked=occupied()||!!batch||listing||fetching;
    if(!scan&&!problem&&!reading&&folder&&!blocked)void read();
    const q=quality.value,one=scope.value==='one',r=selectedRow();
    const valid=r&&file?.revision===r.revision;
    if(shown!==file?.name){shown=file?.name;force.checked=false;}
    if(!one||!r?.dest||!valid)force.checked=false;
    const unavailable=quality.selectedOptions[0].disabled;
    quality.disabled=blocked||(!models.ef&&!models.live);
    scope.disabled=force.disabled=blocked;
    $('srRefresh').disabled=blocked||reading||!folder;
    $('srForceLine').hidden=!one||!r?.dest||!valid;
    $('srPath').textContent='upscaled/'+q+'/';
    watch.disabled=blocked||!!loading||!valid||!r.ready||sequence;
    const watching=playingName===q+'/'+r?.output_name;
    const format=q==='FHD2'?'FHD':q==='720P'?'720p':q;
    watch.textContent=format+(watching&&!paused?t(' 一時停止| · Pause'):t(' を再生| · Play'));
    if(watching)$('rvPlay').textContent=loading?t('読み込みを中止|Stop loading'):t('元動画を再生|Play source');
    if(job&&state.operation==='upscale'&&!submitting)job.saved=state.upscale_done||0;
    const active=job&&state.operation==='upscale'&&state.busy?state.upscale_name:'';
    const rows=job?.rows||targets(),required=job?.queue||rows.filter(r=>!r.ready||force.checked);
    const count=required.length,conflict=rows.some(r=>r.conflict)&&!force.checked;
    const latest=scan?.rows.filter(r=>r.latest)||[],total=scan?.total||0;
    const done=latest.filter(r=>r.ready||job?.queue.slice(0,job.saved).includes(r)).length;
    $('srCoverage').textContent=scan?t('最新 |Latest ')+done+'/'+total+t(' 済 · 未処理 | ready · pending ')+
      (latest.length-done)+t(' · 未生成 | · no render ')+(total-latest.length):
      problem?t('確認できません|Check failed'):t('出力を確認中…|Checking files…');
    $('srHint').classList.toggle('warn',!!problem||conflict);
    $('srHint').textContent=problem||(conflict?t('同名ファイルがあります。個別テイクで上書きするか、先に退避してください。|Existing file. Move it aside or select One take to confirm replacement.'):
      one?valid?t('テイク確認で選択中 · |Selected in Preview · ')+r.cut+' '+takeId(r):
      !listing&&!file&&$('rvCut').value?$('rvCut').value+t(' · このカットには生成済みのテイクがありません。| · No rendered takes for this cut.'):
      t('テイク確認で対象を選び、動画一覧が古ければ更新してください。|Select a take in Preview or refresh videos.'):
      t('カットインを含みます。行を押すと元動画を確認できます。|Includes inserts. Select a row to preview its source.'));
    $('srSummary').textContent=job?t('保存済み |Saved ')+job.saved+'/'+count:
      t('対象 |Selected ')+rows.length+t(' · スキップ | · Skip ')+(rows.length-count);
    paint(rows,active,blocked);
    run.title='';
    run.disabled=unavailable||blocked||!scan||!count||conflict||(one&&!valid);
    run.textContent=unavailable?t('モデル未配置|Model missing'):count?format+' · '+count+t('件を処理| · Upscale'):scan&&rows.length?t('処理済み|Up to date'):t('対象なし|No targets');
  }
  function request(){
    const r=selectedRow();
    return {...params(),key:scan.key,scope:scope.value,name:r?.name,revision:r?.revision,force:force.checked};
  }
  function start(){
    if(run.disabled||!scan)return;
    const payload=request(),rows=targets();
    job={rows,queue:rows.filter(r=>!r.ready||payload.force),saved:0};
    void exclusive(async()=>{
      try{
        await saveDraft();
        viewer.leaveOutput();viewer.pause();releaseAudio();
        await dispatch('upscale',payload);
      }finally{job=null;invalidate();}
    });
  }
  watch.onclick=async()=>{
    if(watch.disabled)return;
    const payload=request(),n=generation;
    fetching=true;controls();
    try{
      const f=await call('upscale_preview',payload);
      if(n===generation&&tab==='upscale'&&shown===payload.name&&!occupied())void viewer.playOutput(f);
    }catch(e){notice(e.message,true);}
    finally{fetching=false;controls();}
  };
  scope.onchange=()=>{force.checked=false;list.scrollTop=0;controls();};
  force.onchange=controls;
  quality.onchange=$('srRefresh').onclick=()=>{viewer.leaveOutput();invalidate();controls();};
  return {sync,invalidate,start,selectOne};
})();
