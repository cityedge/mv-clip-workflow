// Runs inside the viewer. Stable file versions survive a fresh catalogue's
// random access tokens. Keep only compressed images, never a library of videos.
const covers=(()=>{
  const limit=32*1024*1024;
  let bytes=0,images={},pending=[],timer,background='',peeked=null,serial=0,total=0;
  const key=f=>f&&(f.revision?JSON.stringify([f.name,f.revision]):f.token);
  const get=f=>frames.get(key(f));
  function put(f,data){
    if(!f||!data?.src||data.src.length>limit)return;
    // A same-name replacement may have arrived between listing and first use.
    if(data.revision)f.revision=data.revision;
    const k=key(f);
    if(frames.has(k))bytes-=frames.get(k).src.length;
    frames.delete(k);
    while(bytes+data.src.length>limit){
      const old=frames.keys().next().value;
      bytes-=frames.get(old).src.length;frames.delete(old);
    }
    frames.set(k,data);bytes+=data.src.length;
  }
  function pause(){
    clearTimeout(timer);timer=null;
    if(background){
      const id=background;background='';
      void call('render_preview',{op:'abort',ticket:id}).catch(()=>{});
    }
  }
  function reset(keep=false){
    pause();++serial;images={};pending=[];peeked=null;total=0;
    $('coverProgress').textContent='';
    if(!keep){frames.clear();bytes=0;}
  }
  function index(stills){
    reset(true);images=stills;
    const live=new Set([...Object.values(images),...groups.flatMap(g=>g.takes)].map(key));
    for(const [k,v] of frames)if(!live.has(k)){frames.delete(k);bytes-=v.src.length;}
    const order=[current(),...cuts].filter(Boolean);
    const candidates=order.map(c=>files(c.id)[0]||images[c.start_image]);
    for(const c of order)if(c.end_image)candidates.push(images[c.start_image],images[c.end_image]);
    pending=[...new Set(candidates.filter(f=>f&&!get(f)))];
    total=pending.length;
  }
  function saved(id,entry,cover){
    const old=files(id);
    pending=pending.filter(f=>!old.includes(f));
    if(cover?.src&&cover.revision===entry.revision)put(entry,cover);
    if(!get(entry))pending.unshift(entry);
    total=pending.length;
  }
  const idle=()=>root.isConnected&&!occupied()&&!batch&&!listing&&!loading&&!active&&!ticket&&!session&&video.paused
    &&(!requestKey||get(target())||failedFrame===requestKey);
  function schedule(){
    const label=$('coverProgress');
    label.textContent=total>4&&pending.length&&!occupied()&&!batch?t('準備 |Load ')+(total-pending.length)+'/'+total:'';
    label.title=t('サムネイルの準備|Preparing thumbnails');
    if(timer||background||!pending.length||!idle())return;
    timer=setTimeout(load,60);
  }
  async function load(){
    timer=null;
    if(!idle())return;
    pending=pending.filter(f=>!get(f));
    const wanted=pending.slice(0,4);
    if(!wanted.length){$('coverProgress').textContent='';return;}
    const id=background=crypto.randomUUID().replaceAll('-','');
    const req={op:'covers',folder,ticket:id,args:{tokens:wanted.map(f=>f.token)}};
    const valid=()=>background===id&&folder===req.folder&&root.isConnected;
    try{
      while(valid()&&idle()){
        const reply=await call('render_preview',req);
        if(!valid())return;
        if(!reply.wait){
          for(const f of wanted)put(f,reply.value?.[f.token]);
          pending=pending.slice(wanted.length);
          return;
        }
        if(reply.wait==='generation')return;
        req.poll=reply.wait==='poll';
        await sleep(120);
      }
    }catch{
      if(valid())pending=pending.slice(wanted.length);
    }finally{
      if(valid()){
        background='';schedule();
      }
    }
  }
  const start=id=>get(images[cuts.find(c=>c.id===id)?.start_image])?.src||'';
  async function asset(path){
    const image=images[path===scene.image?current().start_image:current().end_image];
    const cached=get(image),generation=serial;
    if(cached)return cached;
    const data=await call('image_thumbnail',{path});
    if(generation===serial)put(image,data);
    return data;
  }
  // Show the requested cut before waiting for draft persistence or mv_scene.
  // Keep the editor's actual selection unchanged until the request succeeds.
  function peek(id){
    if(!visible()||listing||id===selected)return;
    const clip=files(id)[0],src=clip?get(clip)?.src:start(id);
    if(!src)return;
    stop();peeked={id,src,clip};sync();
  }
  function showPeek(){
    if(!peeked)return false;
    const {id,src,clip}=peeked;
    showTakeSeed(clip);
    $('rvFile').textContent=clip?.name||id+' · '+t('開始画像|Start');
    $('emptyVideo').hidden=true;
    $('still').hidden=!!clip;frame.hidden=!clip;
    if(clip){if(frame.src!==src)frame.src=src;}
    else setStill(src,'開始画像|Start');
    for(const control of [cut,take,$('rvPlay'),$('rvMode'),$('rvPrev'),$('rvNext'),$('fixWatch')])control.disabled=true;
    return true;
  }
  return {get,put,reset,index,saved,schedule,pause,asset,start,peek,showPeek,release:()=>{peeked=null;}};
})();

// Values belong to the displayed take. Never read or change the editor's Seed.
function showTakeSeed(clip){
  const box=$('rvSeed');
  const signature=JSON.stringify([root.lang,clip?.token,clip?.seed,clip?.repair_seed,clip?.source_seed]);
  if(box.dataset.signature===signature)return;
  box.dataset.signature=signature;
  box.replaceChildren();
  box.hidden=!clip?.take;
  if(box.hidden)return;
  const row=(label,value)=>{
    const line=text('small','');
    line.append(text('span',label));
    if(Number.isSafeInteger(value)&&value>=0){
      const number=text('b',String(value)),copy=text('button',t('コピー|Copy'));
      copy.type='button';
      copy.setAttribute('aria-label',label+t('をコピー| · Copy'));
      copy.onclick=async()=>{
        try{
          await navigator.clipboard.writeText(number.textContent);
          if(!line.isConnected)return;
          copy.textContent=t('コピー済|Copied');
          setTimeout(()=>{copy.textContent=t('コピー|Copy');},1500);
        }catch{
          // Colab may block clipboard access inside the output iframe.
          if(!number.isConnected)return;
          const range=document.createRange(),selection=window.getSelection();
          range.selectNodeContents(number);selection.removeAllRanges();selection.addRange(range);
          copy.textContent=/Mac/.test(navigator.platform)?'⌘C':'Ctrl+C';
        }
      };
      line.append(number,copy);
    }else line.append(text('span',t('記録なし|Not recorded')));
    box.append(line);
  };
  if(clip.repair_seed!=null){
    if(clip.source_seed!=null)row(t('元動画Seed|Source seed'),clip.source_seed);
    row(t('補修Seed|Repair seed'),clip.repair_seed);
  }else row(t('生成Seed|Seed'),clip.seed);
}

// null follows the editor, '' means an unassigned video. Only explicit preview
// navigation or a sequence handoff may set a separate single-cut target.
let reviewId=null;
function reviewCut(){
  if(sequence)return;
  // The editor's unrendered cut can also appear as a start-image option.
  reviewId=cut.value===selected&&!files(selected).length?null:cut.value;
}
// In a sequence the dropdown may already point ahead of the displayed frame.
// Single navigation releases the previous frame and marks the request at once.
const playhead=(()=>{
  let id='',token='',status='';
  function update(){
    let next='',state='';
    if(cut.value!==reviewId)reviewId=null;
    const single=!sequence&&reviewId&&file();
    if(single?.take&&!faceMode()&&!finished){
      next=reviewId;
      token='';
      state=url&&loaded===single.token&&!video.paused&&!video.ended?'playing':'paused';
    }else if(sequence&&url&&!video.hidden&&!finished){
      if(video.currentSrc===url&&video.readyState>=2){
        if(token!==loaded){
          const group=groups.find(g=>g.takes.some(f=>f.token===loaded));
          next=group?.id||'';
          token=next?loaded:'';
        }else next=id;
      }else next=id; // Wait for the new player's first decoded frame.
      if(next)state=loading||video.paused||video.ended?'paused':'playing';
    }else token='';
    if(id===next&&status===state)return;
    id=next;status=state;
    markCut(true);
  }
  function paint(button){
    const here=!!id&&button.dataset.cut===id;
    if(here){
      button.dataset.playhead=status;
      button.setAttribute('aria-description',status==='playing'?
        t('プレビュー再生中|Playing preview'):t('プレビュー選択中|Preview selected'));
    }else if(button.dataset.playhead){
      delete button.dataset.playhead;
      button.removeAttribute('aria-description');
    }
    return here;
  }
  function edit(requested){
    if(!id||id!==requested)return false;
    if(!sequence){
      if(tab!=='one'||loading||listing||!file()?.take)return false;
      void handoff('one');
      return true;
    }
    if(token!==loaded)return false;
    if(batch||occupied()||listing)return true;
    // Cancel any next-cut transfer before it can replace the displayed frame.
    pause();
    if(loading||cut.value!==id||file()?.token!==token)draw(id,playingName);
    void handoff('one');
    return true;
  }
  return {get id(){return id;},get shown(){return token===loaded?id:'';},update,paint,edit};
})();

// Keep the displayed cut when leaving a sequence, even if the dropdown has
// advanced and the next transfer is still pending. No draft is loaded here.
function leaveSequence(name){
  if(!sequence||listing)return;
  const id=playhead.shown||cut.value;
  const preferred=id===cut.value&&name?name:playingName||take.value;
  if(batch)browsing=true;
  sequence=false;
  stop(!!url&&playingName===preferred);
  reviewId=id;
  draw(id,preferred);
}
take.addEventListener('pointerdown',e=>{if(e.button===0)leaveSequence();});
take.addEventListener('keydown',e=>{
  if(!['Tab','Escape','Shift','Alt','Control','Meta'].includes(e.key))leaveSequence();
});

// Never fall back to the editor while waiting for the requested take.
function reviewTarget(){
  if(!sequence){
    if(reviewId===null)return null;
    const clip=file();
    if(!reviewId||!clip?.take||listing)return '';
    const decoded=url&&loaded===clip.token&&video.currentSrc===url&&video.readyState>=2;
    return decoded||covers.get(clip)?reviewId:'';
  }
  if(playhead.shown)return playhead.shown;
  // After a stop, a first-frame thumbnail can be the only visible media.
  return !url&&!listing&&file()?.take&&covers.get(file())?cut.value:'';
}
function syncRetake(){
  const button=$('run');
  if(tab!=='one'||session)return;
  const id=reviewTarget();
  const target=id??selected,c=cuts.find(x=>x.id===target);
  const issue=!c?'':target===selected?availabilityIssue(c):problem(c);
  button.disabled=!!(occupied()||session11.offline||!c||issue||(target===selected&&!hasScene()));
  button.title=session11.offline?t('生成にはComfyUI接続が必要です|Connect to ComfyUI to generate'):issueLabel(issue);
  button.textContent=id===''?t('映像待ち|Waiting for video'):
    !target?t('生成|Generate'):
    (id&&id!==selected?t('表示中の |Preview · '):'')+target+
    (id||c?.completed?t(' を再生成| · Retake'):t(' を生成| · Generate'));
}
// Freeze on press so a cut boundary between pointerdown and click cannot
// silently switch the target. Keyboard activation follows the same rule.
function pinRetake(){
  if(tab==='one'&&sequence&&reviewTarget()&&!occupied())leaveSequence();
}
$('run').addEventListener('pointerdown',e=>{if(e.button===0)pinRetake();});
$('run').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' ')pinRetake();});
function retake(){
  const id=reviewTarget();
  if(id===null)return false;
  if(!id||occupied()||listing||$('run').disabled)return true;
  leaveSequence();
  const clip=file();
  if(cut.value!==id||!clip?.take)return true;
  void exclusive(async()=>{
    if(id!==selected){
      await selectCut(id,false,true);
      if(tab==='one')void thumbnails();
    }
    if(!hasScene()||selected!==id)throw Error(id+' · '+t('カットを読み込めません|Cannot load this cut'));
    const issue=availabilityIssue(current());
    if(issue)throw Error(id+' · '+issueLabel(issue));
    drawSources(true,clip.name);
    align(id,clip.name,true);
    await run('mv_generate');
  });
  return true;
}

video.onplay=()=>{if(!video.paused)pauseAudition();};
function toggleSequence(){
  if(sequence){
    leaveSequence();
    if(url)video.currentTime=0; // The explicit Single button still rewinds.
    return;
  }
  const id=cut.value,latest=files(id)[0];
  // Reuse a loaded first clip only when it is the latest take of this main cut.
  const main=rows[cut.selectedIndex]?.kind==='main';
  const reuse=main&&!!url&&loaded===latest?.token;
  // play() can adopt a prefetch of this same take without starting a second transfer.
  if(!main||!warm||warm.token!==latest?.token)stop(reuse);
  if(reuse)video.currentTime=0;
  sequence=true;
  $('still').hidden=true;
  draw(id);
  if(!rows.length)feedback('本編テイクがありません。|No main cuts.');
  else void play(file());
}
