const renderViewer=(()=>{
    Object.assign(text.ja,{
      rvTitle:'生成済みクリップをプレビュー',rvSingle:'単体再生（全テイク）',rvSequence:'本編を連続再生（最新テイク）',
      rvRefresh:'動画一覧を更新',rvCut:'カット',rvTake:'テイク',rvPrev:'前のカット',rvNext:'次のカット',
      rvPlay:'再生',rvPause:'一時停止',rvOther:'その他',rvChoose:'作品を選んでください。',rvEmpty:'再生できる動画がありません。',
      rvCancel:'読み込みを中止',rvCancelList:'一覧取得を中止',rvStopped:'読み込みを中止しました。「再生」で選択中の動画を読み直せます。',rvListStopped:'動画一覧の取得を中止しました。',
      rvList:'動画一覧を取得中…',rvRead:'読み込み中…',rvWait:'生成処理を優先しています…',rvManual:'動画の再生ボタンを押してください。',
      rvError:'再生できません。動画を確認し、一覧を更新してください。',rvEnd:'連続再生が終了しました。',
      rvNote:'音声は各動画のものです。連続再生は未生成カットとカットインを省きます。生成中は先読みを休止するため、切り替え時に間が空くことがあります。「このカットを適用」で現在のカット設定を読み込みます。'
    });
    Object.assign(text.en,{
      rvTitle:'Preview rendered clips',rvSingle:'Single clip (all takes)',rvSequence:'Play main cuts (latest takes)',
      rvRefresh:'Refresh videos',rvCut:'Cut',rvTake:'Take',rvPrev:'Previous cut',rvNext:'Next cut',
      rvPlay:'Play',rvPause:'Pause',rvOther:'Other',rvChoose:'Select a project.',rvEmpty:'No videos available.',
      rvCancel:'Cancel loading',rvCancelList:'Cancel listing',rvStopped:'Loading stopped. Press Play to retry the selected clip.',rvListStopped:'Video list cancelled.',
      rvList:'Listing videos…',rvRead:'Loading…',rvWait:'Waiting for generation…',rvManual:'Press play on the video.',
      rvError:'Cannot play video. Check the file and refresh the list.',rvEnd:'End of sequence.',
      rvNote:'Uses clip audio. Sequence skips missing cuts and cut-ins. Prefetch pauses during generation. There may be gaps. Apply this cut loads its current settings.'
    });
    const viewer=$('renderViewer'),video=$('rvVideo'),cut=$('rvCut'),take=$('rvTake'),mode=$('rvMode');
    const t=k=>text[language][k], sequence=()=>mode.value==='sequence';
    const idle=()=>!mvBatch&&!mvRequest&&!requesting&&!busy&&!uploading&&!downloading&&!finished;
    let folder='',epoch=0,groups=[],rows=[],url='',loadedToken='',active=null,ahead=null,loading=false,listing=false;
    let status='',detail='',chain=Promise.resolve(),reader=new AbortController();
    const current=()=>rows[cut.selectedIndex], item=()=>current()?.takes[take.selectedIndex];
    const live=n=>n===epoch&&viewer.open&&root.isConnected&&folder===$('mvProject').value&&!finished;
    function message(key='',suffix='',error=false){
      status=key;detail=suffix;
      $('rvStatus').textContent=(key?t(key):'')+suffix;
      $('rvStatus').dataset.error=String(error);
    }
    function sync(){
      if(!viewer.open)return;
      if(finished||folder!==$('mvProject').value){close();return;}
      $('rvRefresh').disabled=!folder;
      $('rvRefresh').textContent=t(listing?'rvCancelList':'rvRefresh');
      $('rvRefresh').classList.toggle('rvCancel',listing);
      $('rvPlay').disabled=!item();
      $('rvPlay').textContent=t(loading?'rvCancel':video.paused?'rvPlay':'rvPause');
      $('rvPlay').classList.toggle('rvCancel',loading);
      $('rvPrev').disabled=cut.selectedIndex<=0;
      $('rvNext').disabled=cut.selectedIndex<0||cut.selectedIndex>=rows.length-1;
      $('rvApply').disabled=!idle()||!current()?.id||!mvCuts.some(c=>c.id===current().id&&c.ready);
      if(!idle()&&ahead&&active){ahead=null;active.cancel();}
    }
    function release(){
      video.pause();
      if(url){video.removeAttribute('src');video.load();URL.revokeObjectURL(url);url='';}
      loadedToken='';video.controls=true;video.style.aspectRatio='';video.hidden=true;
    }
    function reset(hold=false){
      ++epoch;
      reader.abort();reader=new AbortController();chain=Promise.resolve();
      active?.cancel();active=null;ahead=null;loading=false;listing=false;
      if(!hold)release();
      message();
    }
    function stopLoading(){
      const wasListing=listing;
      // Keep the selection and the previous frame. The old clip's controls must
      // not start playback while the selection points at the next clip.
      reset(true);
      message(wasListing?'rvListStopped':'rvStopped');
      sync();
    }
    function close(){
      viewer.open=false;reset();folder='';groups=[];rows=[];
      cut.replaceChildren();take.replaceChildren();$('rvCount').textContent=$('rvFile').textContent='';
      $('rvPicker').hidden=true;
    }
    // Only preview RPCs are serialized here. Generation, cancellation and status never wait on this chain.
    function rpc(n,op,args={},speculative=false,allowed=()=>true){
      const {signal}=reader;
      const request={op,args,folder,ticket:Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')};
      // Abort only this preview ticket. Never call the generation cancel endpoint.
      const abort=()=>{void call('render_preview',{op:'abort',ticket:request.ticket}).catch(()=>{});};
      const task=chain.then(async()=>{
        if(!live(n))throw new Error('Preview cancelled');
        signal.addEventListener('abort',abort,{once:true});
        while(live(n)&&allowed()){
          if(speculative&&!idle())break;
          if(op!=='download_close'&&(uploading||downloading||requesting||(mvBatch&&!busy))){
            message('rvWait');await new Promise(r=>setTimeout(r,500));continue;
          }
          // Leave room for status and cancel callbacks between foreground video chunks.
          if((busy||mvBatch)&&op==='download_chunk'&&!request.poll){
            await new Promise(r=>setTimeout(r,100));
            if(!live(n)||!allowed()||speculative)break;
          }
          const reply=await LTX25Upload.bounded(call('render_preview',request),30000,signal);
          if(!live(n)||!allowed())break;
          if(!reply.wait)return reply.value;
          request.poll=reply.wait==='poll';
          if(reply.wait==='generation'&&!speculative)message('rvWait');
          await new Promise(r=>setTimeout(r,reply.wait==='generation'?800:120));
        }
        throw new Error('Preview cancelled');
      }).finally(()=>signal.removeEventListener('abort',abort));
      chain=task.catch(()=>{});
      return task;
    }
    async function fetchClip(n,file,speculative=false){
      // A timed-out chunk must stop polling even if the user keeps this clip selected.
      let transferring=true;
      const transfer=LTX25Download.create((op,args)=>{
        if(op==='download_close')transferring=false;
        return rpc(n,op,args,speculative,()=>transferring||op==='download_close');
      },s=>{
        if(live(n)&&!speculative&&s.phase==='receiving')message('rvRead',' '+Math.floor(100*s.received/s.total)+'%');
      },{timeoutMs:120000});
      active=transfer;
      try{return (await transfer.fetch('video',file.token)).blob;}
      finally{if(active===transfer)active=null;}
    }
    function prefetch(){
      const next=rows[cut.selectedIndex+1]?.takes[0];
      if(!sequence()||!next||!idle()||ahead||active||!live(epoch))return;
      ahead={token:next.token,blob:fetchClip(epoch,next,true).catch(()=>null)};
    }
    async function play(){
      const n=epoch,file=item();
      if(!live(n)||loading||!file)return;
      if(url&&loadedToken===file.token&&!video.paused){video.pause();return;}
      if(loadedToken!==file.token){
        // Leave the decoded frame and the player in place while waiting for the next file.
        if(url){video.pause();video.controls=false;}
        loading=true;sync();message('rvRead');
        try{
          const cached=ahead?.token===file.token?ahead.blob:null;
          ahead=null;
          let blob=await cached;
          if(!live(n))return;
          if(!blob)blob=await fetchClip(n,file);
          if(!live(n))return;
          const previous=url;
          if(previous&&video.videoWidth)video.style.aspectRatio=video.videoWidth+' / '+video.videoHeight;
          url=URL.createObjectURL(blob);loadedToken=file.token;
          video.src=url;video.hidden=false;message();
          if(previous)URL.revokeObjectURL(previous);
        }catch(error){
          if(live(n))message('rvError',' '+error.message,true);
          return;
        }finally{if(live(n)){video.controls=true;loading=false;sync();}}
      }
      video.controls=true;message();
      try{await video.play();}
      catch(error){if(live(n)&&url&&error.name!=='AbortError')message('rvManual');}
    }
    function selectTake(){
      $('rvFile').textContent=item()?.name||'';
      sync();
    }
    function selectCut(){
      take.replaceChildren();
      for(const file of current()?.takes||[]){
        const parts=file.take?['T'+String(file.take).padStart(2,'0')]:[file.name];
        if(file.model)parts.push(file.model==='LTX25'?'LTX 2.5':'LTX 2.3',file.method==='full8'?'F8':'8+3');
        take.add(new Option(parts.join(' · '),file.token));
        if(sequence())break;
      }
      take.disabled=sequence();selectTake();
    }
    function draw(){
      rows=groups.filter(g=>!sequence()||g.kind==='main');
      cut.replaceChildren();
      for(const g of rows)cut.add(new Option(g.id?[g.id,g.section].filter(Boolean).join(' · '):t('rvOther'),g.id));
      $('rvPicker').hidden=!rows.length;
      $('rvCount').textContent=String(sequence()?rows.length:rows.reduce((sum,g)=>sum+g.takes.length,0))+' MP4';
      selectCut();
      if(!rows.length)message('rvEmpty');
    }
    async function refresh(){
      reset();folder=$('mvProject').value;
      const n=epoch,previous=current()?.id;
      groups=[];rows=[];cut.replaceChildren();take.replaceChildren();$('rvCount').textContent='';
      $('rvPicker').hidden=true;listing=!!folder;sync();
      if(!folder){message('rvChoose');return;}
      message('rvList');
      try{
        const list=await LTX25Upload.bounded(rpc(n,'list'),120000);
        if(!live(n))return;
        groups=list;message();draw();
        if(!sequence()){
          const group=rows.find(g=>g.takes.some(f=>f.newest));
          if(group){
            cut.value=group.id;selectCut();
            take.value=group.takes.find(f=>f.newest).token;selectTake();
          }
        }else if(rows.some(g=>g.id===previous)){cut.value=previous;selectCut();}
      }catch(error){if(live(n)){reset();message('rvError',' '+error.message,true);sync();}}
      finally{if(live(n)){listing=false;sync();}}
    }
    function move(step){
      const i=cut.selectedIndex+step;
      if(!rows[i])return;
      if(ahead?.token!==rows[i].takes[0].token)reset(sequence());
      cut.selectedIndex=i;selectCut();void play();
    }
    viewer.ontoggle=()=>{if(viewer.open)void refresh();else close();};
    $('rvRefresh').onclick=()=>listing?stopLoading():refresh();
    mode.onchange=()=>{if(!listing&&folder){reset();draw();}};
    cut.onchange=()=>{reset();selectCut();};
    take.onchange=()=>{reset();selectTake();};
    $('rvPlay').onclick=()=>loading?stopLoading():play();
    $('rvPrev').onclick=()=>move(-1);
    $('rvNext').onclick=()=>move(1);
    $('rvApply').onclick=()=>{
      sync();if($('rvApply').disabled)return;
      const id=current().id;video.pause();void mvRun(()=>mvApply(id));
    };
    video.onloadeddata=()=>{video.style.aspectRatio='';};
    video.onplaying=()=>{message();sync();prefetch();};
    video.onpause=sync;
    video.onended=()=>{
      if(!live(epoch)||!sequence()||!video.ended)return;
      if(rows[cut.selectedIndex+1])move(1);else message('rvEnd');
    };
    video.onerror=()=>{if(url&&video.error){reset();message('rvError','',true);sync();}};
    $('language').addEventListener('change',()=>{
      mode.setAttribute('aria-label',t('rvTitle'));
      const other=Array.from(cut.options).find(o=>!o.value);if(other)other.textContent=t('rvOther');
      message(status,detail,$('rvStatus').dataset.error==='true');sync();
    });
    mode.setAttribute('aria-label',t('rvTitle'));
    $('mvProject').addEventListener('change',close);
    window.addEventListener('ltx25-connected',close);
    window.addEventListener('pagehide',close);
    const observer=new MutationObserver(()=>{if(!root.isConnected){observer.disconnect();close();}});
    observer.observe(document.body,{childList:true,subtree:true});
    return {sync,close};
  })();
