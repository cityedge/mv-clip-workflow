// One catalogue and one player for the whole project. Only a foreground request
// or one speculative next take may transfer data. Job control never waits for it.
const viewer=(()=>{
  const video=$('rvVideo'),cut=$('rvCut'),take=$('rvTake');
  let groups=[],rows=[],sequence=false,listing=false,loading=false,version=0;
  let fresh=false,browsing=false,posterCut='';
  let arrivals=[];
  let active=null,ahead=null,ticket='',url='',loaded='',posterUrl='',message='',playingName='';
  const frame=$('rvFrame'),frames=new Map(),warmLimit=16*1024*1024;
  let frameTimer,warmTimer,requestKey='',warm=null,manualStill=false,skipWarm='',failedFrame='';
  const files=id=>groups.find(g=>g.id===id)?.takes||[];
  const file=()=>rows[cut.selectedIndex]?.takes.find(f=>f.name===take.value);
  const valid=n=>n===version&&root.isConnected&&!finished;
  function feedback(s='',error=false){
    message=s;$('rvStatus').textContent=t(s);$('rvStatus').classList.toggle('error',error);
  }
  function release(){
    video.pause();
    if(url){video.removeAttribute('src');video.load();URL.revokeObjectURL(url);}
    url=loaded=playingName='';video.controls=true;video.hidden=true;
  }
  function stop(hold=false){
    ++version;
    clearTimeout(frameTimer);clearTimeout(warmTimer);
    requestKey='';warm=null;manualStill=false;skipWarm=failedFrame='';
    if(ticket)void call('render_preview',{op:'abort',ticket}).catch(()=>{});
    ticket='';active?.cancel();active=null;ahead=null;listing=loading=false;
    if(!hold)release();else{video.pause();video.controls=true;}
    feedback();
  }
  function clear(){
    stop();groups=[];rows=[];arrivals=[];sequence=fresh=browsing=false;posterUrl=posterCut='';
    frames.clear();frame.hidden=true;frame.removeAttribute('src');
    cut.replaceChildren();take.replaceChildren();$('still').hidden=true;
  }
  const faceMode=()=>!batch&&(tab==='face'||(tab==='monitor'&&previous==='face'));
  const target=()=>faceMode()?source():file();
  const visible=()=>!session&&tab!=='monitor'&&!!$('viewer').getClientRects().length;
  function cancelPending(){
    if(!listing&&(requestKey||loading||warm||active||ahead))stop(true);
  }
  function mount(f,blob){
    const old=url;
    url=URL.createObjectURL(blob);loaded=f.token;playingName=f.name;
    video.src=url;video.hidden=false;$('still').hidden=true;
    if(old)URL.revokeObjectURL(old);
  }
  function warmVideo(n,f){
    if(!valid(n)||!visible()||occupied()||batch||active||loading||listing||url||manualStill||
       target()?.token!==f.token||skipWarm===f.token)return;
    // Only this take can be primed. A Play click adopts the in-flight transfer.
    const job=warm={token:f.token,task:fetchClip(n,f,true).catch(()=>null)};
    job.task.then(blob=>{
      if(!valid(n)||warm!==job)return;
      warm=null;
      if(blob&&!occupied()&&visible()&&target()?.token===f.token){
        mount(f,blob);sync();
      }
    });
  }
  async function prepareFrame(n,f){
    const current=()=>valid(n)&&requestKey===f.token&&target()?.token===f.token&&!url&&!loading&&!listing;
    if(!current()||!visible()){if(valid(n)&&requestKey===f.token)requestKey='';return;}
    let data=frames.get(f.token);
    if(!data){
      try{
        data=await rpc(n,'first_frame',{result_id:f.token});
        if(!current())return;
        if(!data?.src)throw Error('Frame unavailable');
        if(frames.size>=10)frames.delete(frames.keys().next().value);
        frames.set(f.token,data);
        sync();
      }catch{
        if(current()){
          failedFrame=f.token;sync();
        }
        return;
      }
    }
    // A short dwell avoids transferring a whole MP4 while flicking through cuts.
    if(!batch&&!occupied()&&data.bytes<=warmLimit&&skipWarm!==f.token){
      warmTimer=setTimeout(()=>warmVideo(n,f),750);
    }
  }
  function stage(clip){
    const start=!clip&&!sequence&&cut.value===selected&&posterCut===selected&&posterUrl;
    const showStart=start&&!listing&&!loading&&!url;
    if(!manualStill){
      $('still').hidden=!showStart;
      if(showStart&&$('still').src!==posterUrl)setStill(posterUrl,'開始画像|Start');
    }
    const data=frames.get(clip?.token);
    const showFrame=!!data&&!listing&&!manualStill&&(!url||loaded===clip.token&&video.readyState<2);
    if(showFrame&&frame.src!==data.src)frame.src=data.src;
    frame.hidden=!showFrame;
    $('emptyVideo').hidden=!video.hidden||!$('still').hidden||showFrame;
    $('emptyVideo').textContent=listing?t('一覧を取得中…|Loading list…'):loading?t('読み込み中…|Loading…'):
      !clip?t('テイクなし|No take'):failedFrame===clip.token?t('先頭画像を取得できません。再生をお試しください。|First frame unavailable. Try Play.'):
      state.busy&&state.phase!=='generating'?t('生成処理を優先しています…|Waiting for generation…'):t('先頭フレームを取得中…|Loading first frame…');
    if(!clip||url||manualStill||listing||loading||finished||!visible()||requestKey===clip.token)return;
    if(state.busy?state.phase!=='generating':lock)return;
    requestKey=clip.token;
    const n=version;
    frameTimer=setTimeout(()=>void prepareFrame(n,clip),data?0:180);
  }
  function sync(){
    const face=faceMode(),clip=target(),id=cut.value;
    const different=id!==selected;
    $('handoff').hidden=face||!id||!clip?.take||!!batch;
    $('openCut').hidden=!different&&tab!=='batch';
    $('openCut').textContent=id+t(' の設定を開く| · Edit');
    $('openRepair').textContent=id+' '+takeId(clip)+t(' を顔補修| · Repair');
    $('openRepair').disabled=$('openCut').disabled=!!(occupied()||loading||listing||(playingName&&playingName!==clip?.name));
    $('rvCut').classList.toggle('different',different&&!!clip);
    $('rvMode').setAttribute('aria-pressed',sequence);
    $('viewerTitle').textContent=face?t('補修プレビュー|Repair preview'):sequence?t('本編プレビュー|Sequence'):t('テイク確認|Preview');
    $('selectors').hidden=face;
    $('rvRefresh').textContent=listing?t('一覧取得を中止|Stop listing'):fresh?t('新着あり · 更新|New takes · Refresh'):t('↻ 動画一覧を更新|↻ Refresh videos');
    $('rvRefresh').disabled=!folder||finished||(!listing&&!!lock&&!state.busy);
    $('rvMode').textContent=sequence?t('単体に戻る|Single'):t('全編プレビュー|Sequence');
    $('rvMode').hidden=face;$('rvMode').disabled=!groups.length||listing;
    cut.disabled=listing||!rows.length;take.disabled=sequence||listing||!file();
    $('rvPrev').hidden=$('rvNext').hidden=face;
    $('rvPrev').disabled=listing||cut.selectedIndex<=0;
    $('rvNext').disabled=listing||cut.selectedIndex<0||cut.selectedIndex>=rows.length-1;
    const playing=f=>!video.paused&&playingName===f?.name;
    $('rvPlay').textContent=loading?t('読み込みを中止|Stop loading'):playing(clip)?t('一時停止|Pause'):
      face?t('補修前を再生|Play source'):t('再生|Play');
    $('rvPlay').disabled=!loading&&(!clip||listing||finished);
    $('rvPlay').classList.toggle('danger',loading);
    const fix=face&&repaired();
    $('fixWatch').hidden=!fix;$('fixWatch').disabled=loading||listing;
    $('rvPlay').classList.toggle('primary',!fix);
    $('fixWatch').classList.toggle('primary',!!fix);
    $('fixWatch').textContent=fix?takeId(fix)+(playing(fix)?t(' 一時停止| · Pause'):t(' 結果を再生| · Result')):t('補修結果を再生|Play repaired');
    $('rvFile').textContent=face?[t('補修元 |Source ')+takeId(clip),fix&&t('結果 |Result ')+takeId(fix),playingName].filter(Boolean).join(' · '):
      [different&&clip&&t('編集中 |Editing ')+selected,playingName||clip?.name].filter(Boolean).join(' · ');
    if(face&&!clip)$('rvFile').textContent='';
    stage(clip);
  }
  // The last scan and this project's newly saved takes both provide valid tokens.
  async function rpc(n,op,args={},speculative=false){
    const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
    const req={op,args,folder,ticket:id};
    const until=Date.now()+120000;
    ticket=id;
    try{
      while(valid(n)&&ticket===id){
        if(speculative&&occupied())break;
        if((batch&&!state.busy||submitting)&&op!=='download_close'){
          await sleep(300);continue;
        }
        if(state.busy&&op==='download_chunk'&&!req.poll)await sleep(100);
        if(!valid(n)||ticket!==id)break;
        const reply=await call('render_preview',req);
        if(!valid(n)||ticket!==id)break;
        if(!reply.wait)return reply.value;
        if(Date.now()>until)throw Error(t('読み込み時間超過|Preview timed out'));
        if(reply.wait==='generation'&&!speculative)feedback('生成処理を優先しています…|Waiting for generation…');
        req.poll=reply.wait==='poll';
        await sleep(reply.wait==='generation'?800:120);
      }
      throw Error('Preview cancelled');
    }finally{if(ticket===id)ticket='';}
  }
  function fillTakes(name){
    const entries=rows[cut.selectedIndex]?.takes||[];
    options(take,(sequence&&entries.length?[entries.find(f=>f.name===name)||entries[0]]:entries).map(f=>[f.name,labelTake(f)]),name);
    sync();
  }
  function draw(id,name){
    rows=groups.filter(g=>sequence?g.kind==='main':true);
    options(cut,rows.map(g=>[g.id,g.id?[g.id,g.section].filter(Boolean).join(' · '):t('その他|Other')]),id);
    if(!sequence&&!files(id).length&&id){
      cut.add(new Option(id+' · '+t('未生成|Pending'),id));cut.value=id;
    }
    fillTakes(name);
  }
  // Merge metadata only. Do not scan Drive, replace the video or cancel a transfer.
  function merge(c,entry){
    let group=groups.find(g=>g.id===c.id);
    if(!group){
      group={id:c.id,kind:c.kind,section:c.section,takes:[]};
      const order=new Map(cuts.map((x,i)=>[x.id,i]));
      const at=groups.findIndex(g=>(order.get(g.id)??Infinity)>order.get(c.id));
      groups.splice(at<0?groups.length:at,0,group);
    }
    group.takes=group.takes.filter(f=>f.name!==entry.name);
    group.takes.unshift(entry);
  }
  function savedTake(c,entry){
    if(!entry?.token){fresh=true;sync();return;}
    const id=cut.value,name=take.value;
    if(listing)arrivals.push([c,entry]);
    merge(c,entry);
    draw(cut.selectedIndex<0?c.id:id,id===c.id&&!browsing&&!url&&!loading?entry.name:name);
  }
  function watch(id,name){
    if(!batch||listing||!files(id).some(f=>f.name===name))return;
    browsing=true;
    if($('mobilePreview').offsetWidth){
      root.classList.add('watch');
      $('mobilePreview').textContent=t('設定|Edit');
    }
    sequence=false;
    if(playingName!==name||loading)stop();
    $('still').hidden=true;draw(id,name);
    if(video.paused||playingName!==name)void play(file());
  }
  async function refresh(newest=true,prefer=''){
    if(!folder||finished)return;
    stop();arrivals=[];$('still').hidden=true;listing=true;controls();
    const n=version;
    try{
      const list=await rpc(n,'list');
      if(!valid(n))return;
      groups=list;fresh=false;frames.clear();
      for(const pair of arrivals)merge(...pair);
      let id=selected,name=prefer;
      if(arrivals.length&&newest&&!sequence&&!faceMode()){
        const [c,entry]=arrivals.at(-1);id=c.id;name=entry.name;
      }else if(newest&&!sequence&&!faceMode()){
        const latest=groups.find(g=>g.takes.some(f=>f.newest));
        if(latest){id=latest.id;name=latest.takes.find(f=>f.newest).name;}
      }
      draw(id,name);
      drawSources(true,prefer||(!faceMode()&&id===selected?take.value:''));
      heading();
    }catch(e){
      if(valid(n)){groups=[];for(const pair of arrivals)merge(...pair);drawSources();draw(selected);feedback(e.message,true);}
    }finally{
      if(valid(n)){listing=false;arrivals=[];controls();}
    }
  }
  function align(id,name,sameCut=false){
    sequence=false;if(!sameCut)posterUrl=posterCut='';$('still').hidden=true;
    if(url&&name===playingName){pause();if(!sameCut)video.currentTime=0;draw(id,name);return;}
    if(!listing)stop();else release();
    draw(id,name);
  }
  function enterFace(){
    if(batch)return;
    if(!listing&&file()?.take&&cut.value===selected)drawSources(true,file().name);
    if(fresh&&!url){void refresh(false);return;}
    if(playingName&&playingName===repaired()?.name){sequence=false;return;}
    align(selected,source()?.name,true);
  }
  async function handoff(destination){
    const id=cut.value,clip=file();
    if(!id||!clip?.take||loading||listing||occupied()||(playingName&&playingName!==clip.name))return;
    pause();
    await exclusive(async()=>{
      if(id!==selected)await selectCut(id,false,true);
      drawSources(true,clip.name);
      align(id,clip.name,true);
      go(destination);
    });
  }
  $('openCut').onclick=()=>handoff('one');
  $('openRepair').onclick=()=>handoff('face');
  function startBatch(){
    cancelPending();
    browsing=false;posterUrl=posterCut='';$('still').hidden=true;
  }
  function endBatch(prefer){
    drawSources(true,prefer);
    if(browsing||listing){sync();return;}
    if(fresh){sequence=false;void refresh(false,prefer);return;}
    align(selected,prefer,true);
  }
  function setStill(src,label){
    $('stillLabel').dataset.t=label;$('stillLabel').textContent=t(label);
    $('still').src=src;$('still').hidden=false;
  }
  function still(src,label='開始画像|Start'){
    if(!listing)stop();
    manualStill=true;
    if(cut.value!==selected||sequence){sequence=false;draw(selected,source()?.name);}
    setStill(src,label);sync();
  }
  function poster(src){
    posterUrl=src;posterCut=selected;
    sync();
  }
  async function fetchClip(n,f,speculative=false){
    const transfer=LTX25Download.create((op,args)=>{
      if(!valid(n))return Promise.resolve();
      return rpc(n,op,args,speculative);
    },s=>{
      if(!speculative&&valid(n)&&s.phase==='receiving'){
        const pct=Math.floor(s.received/s.total*100)+'%';
        feedback('読み込み中 '+pct+'|Loading '+pct);
      }
    },{timeoutMs:120000});
    active=transfer;
    try{return (await transfer.fetch('video',f.token)).blob;}
    finally{if(transfer===active)active=null;}
  }
  function prefetch(){
    const next=rows[cut.selectedIndex+1]?.takes[0];
    if(!next||occupied()||!sequence||ahead||active||tab==='monitor'||tab==='face')return;
    ahead={token:next.token,blob:fetchClip(version,next,true).catch(()=>null)};
  }
  async function play(f){
    if(!f||loading||listing)return;
    if(batch)browsing=true;
    if(!url&&warm?.token!==f.token&&!ahead)stop();
    const n=version;
    if(loaded===f.token&&url){
      if(!video.paused){video.pause();return;}
    }else{
      // Keep the last decoded frame visible while the next clip is in flight.
      if(url){video.pause();video.controls=false;}
      loading=true;sync();feedback('読み込み中…|Loading…');
      try{
        const cached=warm?.token===f.token?warm.task:ahead?.token===f.token?ahead.blob:null;
        ahead=warm=null;
        let blob=await cached;
        if(!valid(n))return;
        if(!blob)blob=await fetchClip(n,f);
        if(!valid(n))return;
        mount(f,blob);
      }catch(e){
        if(valid(n))feedback(e.message,true);
        return;
      }finally{if(valid(n)){loading=false;video.controls=true;sync();}}
    }
    feedback();video.controls=true;
    try{await video.play();}catch(e){if(valid(n)&&e.name!=='AbortError')feedback('動画の再生ボタンを押してください。|Press play on the video.');}
  }
  function move(by){
    const i=cut.selectedIndex+by;
    if(!rows[i])return;
    $('still').hidden=true;
    if(ahead?.token!==rows[i].takes[0].token)stop(sequence);
    cut.selectedIndex=i;fillTakes();void play(file());
  }
  function pause(){
    video.pause();
    if(!listing&&(requestKey||loading||active||ahead)){stop(true);sync();}
  }
  function localize(){
    const name=take.value,id=cut.value;
    draw(id,name);feedback(message,$('rvStatus').classList.contains('error'));
  }
  $('rvRefresh').onclick=()=>{
    if(listing){stop();groups=[];for(const pair of arrivals)merge(...pair);arrivals=[];drawSources();draw(selected);controls();return;}
    void refresh();
  };
  $('rvMode').onclick=()=>{
    const id=cut.value;stop();sequence=!sequence;$('still').hidden=true;draw(id);
    if(!rows.length)feedback('本編テイクがありません。|No main cuts.');
  };
  cut.onchange=()=>{if(batch)browsing=true;stop();$('still').hidden=true;fillTakes();};
  take.onchange=()=>{if(batch)browsing=true;stop();$('still').hidden=true;drawSources(true,cut.value===selected?take.value:'');sync();};
  $('rvPrev').onclick=()=>move(-1);$('rvNext').onclick=()=>move(1);
  $('rvPlay').onclick=()=>{
    if(loading){stop(true);skipWarm=target()?.token;feedback('読み込みを中止しました。|Loading cancelled.');sync();return;}
    void play(faceMode()?source():file());
  };
  $('fixWatch').onclick=()=>play(repaired());
  video.onloadeddata=sync;
  video.onplaying=()=>{if(batch)browsing=true;sync();prefetch();};
  video.onpause=sync;
  video.onended=()=>{
    if(!faceMode()&&sequence&&rows[cut.selectedIndex+1]&&video.ended)move(1);
    else sync();
  };
  video.onerror=()=>{if(url&&video.error){stop();skipWarm=target()?.token;feedback('動画を確認し一覧を更新してください。|Check the video and refresh.',true);sync();}};
  function toFace(){
    if(!faceMode()&&!occupied()&&!listing){
      // A sequence may still display the previous frame while waiting for the next take.
      if(loading||(playingName&&playingName!==file()?.name)){
        pause();
        const shown=groups.find(g=>g.takes.some(f=>f.name===playingName));
        if(shown){sequence=false;draw(shown.id,playingName);}
      }
      if(file()?.take&&cut.value&&cut.value!==selected){void handoff('face');return;}
    }
    go('face');
  }
  return {files,align,refresh,clear,pause,still,poster,sync,localize,enterFace,toFace,startBatch,endBatch,savedTake,watch,cancelPending,listing:()=>listing};
})();
