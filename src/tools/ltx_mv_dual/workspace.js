(()=>{
'use strict';
const root=document.getElementById('mv09');
const $=id=>root.querySelector('#'+id), all=q=>[...root.querySelectorAll(q)];
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const t=pair=>pair.split('|')[$('language').value==='en'?1:0]??pair;
const engine=k=>k==='LTX23'?'LTX 2.3':'LTX 2.5', method=k=>k==='full8'?t('フル8|Full 8'):'8+3';
const options=(el,items,value)=>{
  el.replaceChildren(...items.map(([id,label])=>new Option(label,id)));
  if(value!=null&&items.some(([id])=>id===value))el.value=value;
};
const text=(tag,value,cls='')=>{
  const el=document.createElement(tag);el.textContent=value;el.className=cls;return el;
};
const stamp=s=>s==null?'—':Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0');
const number=x=>x==null?'—':Math.round(x).toLocaleString();
const labelTake=f=>!f?.take?f?.name||'':['T'+String(f.take).padStart(2,'0'),f.model&&engine(f.model),
  /_FIX_/i.test(f.name)?'FIX':f.model&&method(f.method)].filter(Boolean).join(' · ');
async function call(action,values={}){
  const reply=window.ltx25TestTransport?await window.ltx25TestTransport(action,values):
    (await google.colab.kernel.invokeFunction('__CALLBACK__',[action,values],{})).data['application/json'];
  if(!reply.ok)throw Error(reply.error);
  return reply.value;
}
let tab='one',previous='one',details=false,session=false;
let folder='',cuts=[],selected='',scene=null,refs=[],defaultEngine='LTX25',defaultMethod='8plus3';
let state={},batch=null,limit=5,lock=false,submitting=false,stopping=false,finished=false;
let revision=0,saved=0,saveTimer,writing=Promise.resolve(),idleTimer,epoch=0,follow=true;
let result=null,audioUrl='',thumbnailEpoch=0,lastRun=null,pending=null,batchSummary=null;
let queueStart='';
let defaultPads={pre:0,post:0};
const sides=['pre','post'];
const padChoice=()=>Object.fromEntries(sides.map(key=>{
  const value=$(key+'Choice').value;
  return [key,value==='inherit'||!value?null:Number(value)];
}));
function framePlan(seconds,pad){
  const pre=pad?.pre??defaultPads.pre,post=pad?.post??defaultPads.post;
  const frames=Math.round(seconds*24),total=frames+pre+post;
  return {pre,post,frames,total,internal:1+8*Math.ceil((total-1)/8)};
}
function showFrames(seconds){
  const plan=framePlan(seconds,padChoice()),hint=$('frameHint');
  const warn=plan.total>720,flf=scene?.mode==='flf2v'&&(plan.pre||plan.post);
  hint.classList.toggle('warn',!!(warn||flf));
  hint.textContent=warn?issueLabel('padding'):[t('出力 |Output ')+plan.frames+' F',t('内部生成 |Generated ')+plan.internal+' F',
    flf?t('開始・終了画像とずれる場合があります|First/last frames may differ'):
      t('前後は保存時にカット（各0〜24 F）|Trim both ends (0–24 F each)')].join(' · ');
  return plan;
}
const detailTabs={one:false,face:false};
const takeId=f=>f?.take?'T'+String(f.take).padStart(2,'0'):'';
const issueLabel=code=>t(({portrait:'参照画像なし|Missing portrait',prompt:'プロンプト不備|Invalid prompt',seed:'Seed不備|Invalid seed',
  draft:'下書き不備|Bad draft',duration:'長さは1〜30秒|Duration 1–30 s',padding:'前後込みで30秒まで|Max 30 s incl. padding',missing:'素材不足|Missing media'})[code]||'');
const timedJob=s=>['generate','repair'].includes(s.operation)&&s.workspace_job;
const runInfo=()=>timedJob(state)?state:lastRun||{};
const progressId=()=>batch?.cut||(state.busy&&timedJob(state)?state.workspace_job.cut:'');

const current=()=>cuts.find(c=>c.id===selected);
const retry=()=>state.repair_retry?'repair_retry':state.phase==='save_failed'?'retry_save':'';
const occupied=()=>lock||state.busy||!!retry()||finished;
const hasScene=()=>!!scene&&!!current()?.ready&&scene.mv_context.cut_id===selected&&scene.mv_context.folder===folder;
const activeEngine=()=>resolve($('engineChoice').value,defaultEngine);
const activeMethod=()=>resolve($('methodChoice').value,defaultMethod);
function resolve(choice,fallback){return choice&&choice!=='inherit'?choice:fallback;}
function notice(msg='',error=false){
  if(error)diagnostics.error(msg);
  $('notice').textContent=msg;$('notice').classList.toggle('error',error);
}
function setChoices(){
  for(const [key,values,fmt,standard] of [['engine',['LTX25','LTX23'],engine,defaultEngine],['method',['8plus3','full8'],method,defaultMethod]]){
    const pairs=values.map(x=>[x,fmt(x)]),choice=$(key+'Choice');
    options($(key+'Default'),pairs,standard);
    options(choice,[['inherit',t('標準 · |Default · ')+fmt(standard)],...pairs],choice.value);
    if(key==='engine')options($('fixEngine'),pairs,$('fixEngine').value||standard);
  }
  const frames=Array.from({length:25},(_,i)=>[String(i),i+'F']);
  for(const k of sides){
    const choice=$(k+'Choice');
    options($(k+'Default'),frames,String(defaultPads[k]));
    options(choice,[['inherit',t('標準 · |Default · ')+defaultPads[k]+'F'],...frames],choice.value);
  }
}
function portraits(){
  const files=refs.map(x=>[x,x]);
  const upload=$('portraitFile')?[
    [':project',t('作品内の画像から選択…|Choose from project…')],
    [':pc',t('PCから取得…|Choose from computer…')]]:[];
  for(const [picker,label] of [[$('refFile'),'使用しない|None'],[$('fixPortrait'),'元の顔のみ|Original face only']]){
    const old=picker.value;
    picker.dataset.previous=old;
    options(picker,[['',t(label)],...upload,...files,
      ...(old&&!refs.includes(old)?[[old,t('画像なし · |Missing · ')+old]]:[])],old);
  }
  refLabel();
}
function portraitPreview(){
  for(const [key,field,where] of [['refThumb','refFile','one'],['fixThumb','fixPortrait','face']]){
    const img=$(key),name=$(field).value;
    const wanted=folder&&name&&refs.includes(name)?JSON.stringify([folder,name]):'';
    if(wanted!==img.dataset.key){
      img.hidden=true;img.removeAttribute('src');img.dataset.key='';
    }
    if(!wanted||batch||state.busy||session||finished||where!==tab||img.dataset.key===wanted)continue;
    img.dataset.key=wanted;
    call('portrait_thumbnail',{folder,name}).then(({src})=>{
      if(img.dataset.key!==wanted)return;
      img.src=src;img.alt=img.title=name;img.hidden=false;
    }).catch(()=>{if(img.dataset.key===wanted)img.dataset.key='';});
  }
}
function refLabel(){
  const msr=activeEngine()==='LTX25',bad=$('refEnabled').checked&&!refs.includes($('refFile').value);
  $('refStatus').textContent=(msr?'MSR V2':'Best Face ID')+(bad?t(' · 画像を選択| · Choose portrait'):'');
  $('refStatus').classList.toggle('warn',bad);
  for(const id of ['msr1','msr2','lora','guidance']){
    $(id).parentNode.hidden=id==='msr2'?(!msr||activeMethod()==='full8'):id==='msr1'?!msr:msr;
  }
  $('refHint').textContent=msr?t('pic1 の記述は省略すると生成時に補います。|Missing pic1 instructions are added at generation.'):
    t('正面から顔が大きく写った写真を選んでください。|Use a close frontal portrait.');
}
function localize(){
  root.lang=$('language').value;
  $('takeCount').setAttribute('aria-label',t('生成回数|Number of takes'));
  $('takeCount').title=t('生成回数 · Seedは−1なら毎回ランダム、固定なら1ずつ加算。実行後は1回に戻ります。|Number of takes · Random each time for −1, otherwise increment the seed by 1. Resets to 1 after use.');
  for(const el of all('[data-t]'))el.textContent=t(el.dataset.t);
  setChoices();portraits();drawCuts();drawSources(true);viewer.localize();layout();
  if(tab==='monitor')updateLog(lastLog,lastLogStatus);
}
function drawCuts(){
  const list=$('cutList'),top=list.scrollTop;
  $('summary').textContent=cuts.filter(c=>c.completed).length+' / '+cuts.length+t(' 済| done');
  list.replaceChildren();$('mvCut').replaceChildren();
  for(const c of cuts){
    const active=progressId()===c.id,failed=!state.busy&&state.error&&timedJob(state)?.folder===folder&&state.workspace_job.cut===c.id;
    const flag=active?(!batch&&state.operation==='repair'?t('補修中|Repairing'):t('生成中|Running')):
      !c.ready?t('素材不足|Missing'):c.issue?t('要確認|Check'):failed?t('エラー|Error'):c.completed?t('生成済み|Done'):c.media_changed?t('素材変更|Changed'):t('未生成|Pending');
    const mode=c.mode.toUpperCase()+' · '+Number(c.run_seconds??c.seconds).toFixed(1)+'s';
    const title=[c.id,c.section,mode,flag].join(' · ');
    const button=document.createElement('button');
    button.dataset.cut=c.id;button.title=title;
    button.append(text('b',c.id),text('small',mode),text('em',flag,!c.ready||c.media_changed||c.issue||failed?'warn':c.completed?'':'pending'));
    list.append(button);$('mvCut').add(new Option(title,c.id));
  }
  list.scrollTop=top;markCut();
}
function markCut(scroll=false){
  $('mvCut').value=selected;
  for(const b of all('[data-cut]')){
    const active=b.dataset.cut===selected;b.setAttribute('aria-current',active);
    if(scroll&&active){
      const list=$('cutList'),y=b.getBoundingClientRect().top-list.getBoundingClientRect().top;
      if(y<0||y+b.offsetHeight>list.clientHeight)list.scrollTop+=y-(list.clientHeight-b.offsetHeight)/2;
    }
  }
}
function ordered(){
  if(pending){
    const index=new Map(cuts.map(c=>[c.id,c]));
    return pending.map(id=>index.get(id)||{id,mode:'—',ready:false,seconds:0});
  }
  const i=cuts.findIndex(c=>c.id===selected);
  if(i<0)return [];
  const queue=cuts.slice(i);
  if($('mvWrap').checked)queue.push(...cuts.slice(0,i));
  return queue.filter(c=>$('mvRedo').checked||!c.completed).slice(0,limit);
}
function problem(c){return c.ready?c.issue:'missing';}
// Colab and some browsers hide the native thumb. Keep the scroll area native
// for touch, keyboard and wheel, and expose its position even while idle.
const updateRail=(()=>{
  const q=$('queue'),rail=$('queueRail'),thumb=$('queueThumb');
  let grab=0;
  function update(){
    const h=q.clientHeight,max=q.scrollHeight-h;
    rail.hidden=!h||max<=0;
    if(rail.hidden)return;
    const size=Math.max(24,h*h/q.scrollHeight);
    thumb.style.height=size+'px';
    thumb.style.transform='translateY('+((h-size)*q.scrollTop/max)+'px)';
  }
  function move(e){
    if(!rail.hasPointerCapture(e.pointerId))return;
    const y=e.clientY-rail.getBoundingClientRect().top-grab;
    q.scrollTop=y*(q.scrollHeight-q.clientHeight)/Math.max(1,rail.clientHeight-thumb.offsetHeight);
  }
  rail.onpointerdown=e=>{
    if(e.button!==0)return;
    grab=e.target===thumb?e.clientY-thumb.getBoundingClientRect().top:thumb.offsetHeight/2;
    rail.setPointerCapture(e.pointerId);move(e);
  };
  rail.onpointermove=move;
  q.onscroll=update;
  new ResizeObserver(update).observe(q);
  return update;
})();
function drawQueue(){
  if(tab!=='batch')return;
  const items=batch?.items||ordered(),remaining=!!pending&&!batch;
  $('resumeBar').hidden=!remaining;
  root.querySelector('.counts').hidden=$('batchOptions').hidden=remaining||!!batch;
  if(remaining)$('resumeFrom').textContent=t('再開位置 |Resume at ')+pending[0];
  const duration=items.reduce((n,c)=>n+(c.run_seconds??c.seconds),0);
  $('queueCount').textContent=items.length+(batch?.repeat?t(' 回 · | takes · '):t(' 件 · | cuts · '))+duration.toFixed(1)+' s';
  for(const b of all('[data-count]'))b.setAttribute('aria-pressed',String(count(b)===limit));
  const rows=items.map((c,i)=>{
    const row=document.createElement('div'),loaded=hasScene()&&c.id===selected;
    const issue=problem(c),action=i<(batch?.saved||0)?t('保存済み|Saved'):issue?issueLabel(issue):
      c.media_changed?t('素材変更|Changed'):c.completed?t('再生成|Retake'):t('新規|New');
    const entry=batch?.takes.get(i),savedName=entry?.name;
    const open=text('button',batch?.repeat?takeId(entry)||((i+1)+'/'+items.length):c.id);
    open.title=savedName?t('保存したテイクを再生|Play saved take'):t('設定を開く|Open settings');
    open.disabled=!savedName&&(occupied()||!c.ready);
    if(c.ready&&!batch)open.dataset.edit='';
    if(savedName){
      row.className='playable';open.className='playSaved';
      row.onclick=()=>viewer.watch(c.id,savedName);
    }else open.onclick=()=>exclusive(async()=>{
      const start=selected;
      await selectCut(c.id);
      if(!pending&&start!==selected)queueStart=start;
      go('one');
    });
    const duration=c.run_seconds??c.seconds,pad=framePlan(duration,c.padding);
    const time=text('span',duration.toFixed(1)+'s');
    if(pad.pre||pad.post)time.append(text('small','+'+pad.pre+'/+'+pad.post+'F','padCount'));
    row.append(open,text('span',c.mode.toUpperCase()),time,
      text('span',engine(loaded?activeEngine():resolve(c.engine_choice,defaultEngine))),
      text('span',method(loaded?activeMethod():resolve(c.method_choice,defaultMethod))),
      text('span',(savedName?'▶ ':'')+action+(c.portrait&&!issue?t(' · 参照| · Ref'):''),issue?'warn':''));
    if(batch?.cut===c.id&&i===batch.saved)row.classList.add('active');
    return row;
  });
  $('queue').replaceChildren(...rows);
  if(!items.length)$('queue').textContent=t('対象のカットがありません。|No eligible cuts.');
  const invalid=items.filter(problem);
  $('queueHint').textContent=invalid.length?invalid.map(c=>c.id+' '+issueLabel(problem(c))).join(' · '):
    batch?batchInfo():!pending&&!$('mvRedo').checked&&current()?.completed?
      selected+t(' は生成済みのため対象外です。| is complete and will be skipped.'):
      items.length?t('カット番号で設定を開く|Select a cut number to edit settings'):'';
  $('queueHint').classList.toggle('warn',!!invalid.length);
  if(batch)$('queue').scrollTop=rows[Math.max(0,batch.saved-2)]?.offsetTop||0;
  updateRail();
}
function batchInfo(){
  const b=batch||batchSummary;
  if(!b)return '';
  const elapsed=stamp(((b.end??Date.now())-b.start)/1000);
  if(b.repeat)return t('連続生成 |Multiple takes ')+elapsed+' · '+t('保存済み |Saved ')+b.saved+'/'+b.items.length;
  const left=b.items.length-b.saved,next=b.items[b.saved+(batch?1:0)];
  return [t('バッチ |Batch ')+elapsed,
    t('残り |Remaining ')+left,next&&t('次 |Next ')+next.id,
    tab==='batch'&&batch?.saved&&t('保存済みの番号で再生|Click a saved ID to play')].filter(Boolean).join(' · ');
}
const count=b=>b.dataset.count==='all'?Infinity:Number(b.dataset.count);
function heading(){
  const c=current(),s=runInfo(),job=s.workspace_job;
  if(tab==='monitor'){
    $('cutTitle').textContent=(s.busy?t('実行中|Running'):job?t('直前の実行|Last run'):t('待機中|Ready'))+(job?' · '+job.cut:'');
    $('section').textContent=job?[job.folder!==folder&&job.folder,job.source?t('顔補修|Face repair'):'',job.engine&&engine(job.engine),job.method&&method(job.method)].filter(Boolean).join(' · '):'';
    $('range').textContent=stamp(s.elapsed);
    $('batchStats').hidden=!(batch||batchSummary);
    $('batchStats').textContent=batchInfo();
  }else if(c){
    $('cutTitle').textContent=(tab==='batch'?(batch?t('処理中 |Processing '):pending?t('選択中 |Selected '):t('開始 |Start ')):'')+c.id;
    $('section').textContent=[c.mode.toUpperCase(),c.section].filter(Boolean).join(' · ');
    const sound=scene?.audio_mode==='file',duration=scene?(sound?+$('end').value-+$('start').value:+$('seconds').value):c.seconds;
    const pad=showFrames(duration);
    $('range').textContent=tab==='face'?takeId(source()):[sound?stamp(+$('start').value):'',duration.toFixed(2)+' s',
      tab==='one'&&(pad.pre||pad.post)?t('前|Pre ')+pad.pre+t(' / 後| / Post ')+pad.post+'F':''].filter(Boolean).join(' · ');
  }
}
function layout(){
  const monitor=tab==='monitor',face=tab==='face',loaded=hasScene();
  const page=session?'session':monitor?'monitor':!selected?'placeholder':face?'face':
    tab==='batch'?'batch':!loaded?'placeholder':details?'singleDetails':'one';
  for(const id of ['placeholder','session','one','singleDetails','face','batch','monitor'])$(id).hidden=id!==page;
  $('faceDetails').hidden=!details;$('fixEdit').hidden=$('fixHint').hidden=details;
  $('resetBroken').hidden=page!=='placeholder'||current()?.issue!=='draft'||!current()?.ready;
  $('placeholder').textContent=!$('resetBroken').hidden?issueLabel('draft'):!folder?t('作品を選択してください。|Select a project.'):!selected?t('カットがありません。|No cuts.'):
    current()?.ready?t('カットを読み込み中…|Loading cut…'):t('素材不足です。素材を確認して一覧を更新してください。|Missing media. Check the files and refresh.');
  $('headline').hidden=session||(!selected&&!monitor);
  $('viewer').hidden=monitor||session;root.classList.toggle('wide',monitor||session);
  $('mobilePreview').textContent=root.classList.contains('watch')?t('設定|Edit'):t('確認|View');
  $('more').hidden=session||!selected||(!face&&(!loaded||tab!=='one'));
  $('more').textContent=details?t('戻る|Back'):t('詳細|Details');
  for(const b of all('[data-tab]'))b.setAttribute('aria-pressed',String(!session&&tab===b.dataset.tab));
  $('inputMedia').hidden=tab!=='one'||!loaded||!!batch;
  $('mediaCut').textContent=selected;
  $('listen').hidden=!loaded||scene.audio_mode!=='file';
  $('audio').hidden=$('inputMedia').hidden||$('listen').hidden||!audioUrl;
  $('unsavedHint').hidden=revision===saved;
  $('unsavedHint').textContent=unsavedText();
  portraitPreview();
  $('draft').textContent=revision===saved?t('保存済み|Saved'):t('未保存|Unsaved');
  heading();refLabel();drawQueue();viewer.sync();showState();
}
function controls(){
  const blocked=occupied(),ready=hasScene();
  for(const el of all('[data-edit],[data-cut],[data-count]'))el.disabled=blocked;
  for(const el of all('[data-project]'))el.disabled=blocked||!folder;
  for(const el of all('[data-field]'))el.disabled=blocked||!ready;
  const i=cuts.findIndex(c=>c.id===selected);
  $('prev').disabled=blocked||i<=0;$('next').disabled=blocked||i<0||i>=cuts.length-1;
  $('restart').disabled=blocked||state.restart_allowed===false;
  $('listen').disabled=blocked||!ready;
  $('fixTake').disabled=blocked||!source()||viewer.listing();
  const run=$('run'),items=tab==='batch'&&!batch?ordered():[],n=items.length;
  run.hidden=!!(state.busy||batch||retry()||session||finished||submitting);
  run.disabled=tab!=='monitor'&&(blocked||(tab==='one'?!ready:tab==='face'?(!source()||viewer.listing()):!n||items.some(problem)));
  run.textContent=tab==='monitor'?root.querySelector('[data-tab="'+previous+'"]').textContent+t('に戻る| · Back'):
    tab==='batch'?(pending?t('残り |Resume ')+n+t('件を再開| cuts'):n+t(' 件を生成| cuts · Generate')):
    tab==='face'?(source()?selected+' '+takeId(source())+t(' を補修| · Repair'):t('テイク未選択|No source take')):
    selected?selected+(current()?.completed?t(' を再生成| · Retake'):t(' を生成| · Generate')):t('生成|Generate');
  $('retry').hidden=!retry()||!!state.busy;$('retry').disabled=lock||finished;
  $('takeCount').hidden=tab!=='one'||run.hidden;
  $('mvDrain').hidden=!batch;$('mvDrain').disabled=!!batch?.cancel;
  $('mvDrain').textContent=batch?.drain?t('停止予約を解除|Keep running'):
    batch?.repeat?t('この生成後に停止|Stop after take'):t('このカット後に停止|Stop after cut');
  $('cancel').hidden=!(state.busy||batch||submitting)||state.manual_restart;
  $('cancel').disabled=stopping||(!batch&&(!state.busy||['saving','restarting'].includes(state.phase)));
  viewer.sync();
}
function go(tabName){
  root.classList.remove('watch');
  if(tabName==='monitor'&&tab!=='monitor')previous=tab;
  const changed=tab!==tabName;
  if(changed||session){viewer.pause();$('audio').pause();}
  if(tab==='one'||tab==='face')detailTabs[tab]=details;
  const from=tab==='monitor'?previous:tab;
  tab=tabName;session=false;details=!!detailTabs[tab];
  if(changed&&tab!=='monitor'&&from!==tab){
    if(tab==='face')viewer.enterFace();
    else if(from==='face'&&!batch)viewer.align(selected,source()?.name,true);
  }
  layout();
  if(tab==='monitor'){scrollLog();void readLog();}
  if(tab==='one'&&!$('images').childElementCount)void thumbnails();
}
function releaseAudio(){
  $('audio').pause();$('audio').removeAttribute('src');$('audio').hidden=true;
  if(audioUrl)URL.revokeObjectURL(audioUrl);audioUrl='';
}
function asSeconds(value){
  return String(value).split(':').reduce((s,x)=>s*60+Number(x),0);
}
function values(){
  if(!hasScene())throw Error(t('カットを選択してください|Select a cut'));
  const v={...scene,engine_default:defaultEngine,method_default:defaultMethod,
    engine:$('engineChoice').value,method:$('methodChoice').value,reference:{enabled:$('refEnabled').checked,name:$('refFile').value},
    prompt:$('prompt').value,seed:$('seed').value?String($('seed').valueAsNumber):'',fit:$('fit').value,shape:$('shape').value,
    padding:padChoice(),padding_default:defaultPads,tiled:$('tiled').checked,guide_memory:scene.mode==='flf2v'&&$('guideMemory').checked};
  delete v.reference_files;
  if(v.audio_mode==='file'){v.start=$('start').value;v.end=$('end').value;}
  else{delete v.start;delete v.end;v.seconds=$('seconds').value;}
  for(const k of ['msr1','msr2','lora','guidance'])v.reference[k]=validNumber($(k))?$(k).valueAsNumber:scene.reference[k];
  return v;
}
// Buttons lock the form before validation. A disabled number input passes native
// validity checks even when empty, so check its actual value and bounds.
function validNumber(el){
  const n=el.valueAsNumber;
  if(!Number.isFinite(n)||(el.min&&n<+el.min)||(el.max&&n>+el.max))return false;
  if(el.step==='any')return true;
  const steps=(n-Number(el.min||0))/Number(el.step||1);
  return Math.abs(steps-Math.round(steps))<1e-7;
}
function invalidField(){
  if(!hasScene())return null;
  const bad=all('input[type=number][data-field]').find(el=>!el.closest('label[hidden]')&&!validNumber(el));
  if(bad)return bad;
  const audio=scene.audio_mode==='file',n=audio?+$('end').value-+$('start').value:+$('seconds').value;
  if(n<1||n>30+(audio?1e-6:0))return $(audio?'end':'seconds');
  return null;
}
function unsavedText(){
  const bad=invalidField();
  return [selected,bad&&fieldLabel(bad),t('未保存の下書きは終了すると失われます。|Unsaved edits will be lost on exit.')].filter(Boolean).join(' · ');
}
function fieldLabel(el){
  return el.closest('label')?.querySelector('span')?.textContent||el.id;
}
function saveDraft(){
  clearTimeout(saveTimer);
  if(!hasScene()||revision===saved)return writing;
  const rev=revision,v=values(),owner=scene;
  const bad=invalidField();
  if(bad)throw Error(selected+' · '+t('1カット → 詳細で確認 · |Single → Details · ')+fieldLabel(bad));
  const task=writing.then(async()=>{
    if(owner!==scene||rev<=saved)return;
    await call('mv_draft',v);saved=rev;
    const c=current();c.engine_choice=v.engine;c.method_choice=v.method;c.padding=v.padding;
    if(saved===revision){
      $('draft').textContent=t('保存済み|Saved');$('unsavedHint').hidden=true;
      c.issue=!v.prompt.trim()?'prompt':v.reference.enabled&&!refs.includes(v.reference.name)?'portrait':'';
      c.portrait=v.reference.enabled?v.reference.name:'';
      c.run_seconds=v.audio_mode==='file'?+v.end-+v.start:+v.seconds;
      if(!c.issue&&framePlan(c.run_seconds,c.padding).total>720)c.issue='padding';
      drawCuts();drawQueue();controls();
    }
  });
  writing=task.catch(e=>notice(e.message,true));
  return task;
}
async function optionalDraft(){
  try{await saveDraft();return '';}
  catch(e){await writing;return e.message;}
}
function edited(e){
  if(!hasScene())return;
  if(e.target.id==='refFile')$('refEnabled').checked=!!$('refFile').value;
  if(['start','end','seconds'].includes(e.target.id))releaseAudio();
  revision++;$('draft').textContent=t('未保存|Unsaved');refLabel();heading();drawQueue();portraitPreview();
  if($('notice').textContent.startsWith(selected+' · '))notice();
  clearTimeout(saveTimer);
  saveTimer=setTimeout(()=>{try{void saveDraft();}catch(e){notice(e.message,true);}},850);
}
function fillScene(v){
  scene=v;revision=saved=0;releaseAudio();$('images').replaceChildren();++thumbnailEpoch;
  if(!v){$('refFile').replaceChildren();return;}
  defaultEngine=v.engine_default;defaultMethod=v.method_default;defaultPads=v.padding_default;
  setChoices();$('engineChoice').value=v.engine;$('methodChoice').value=v.method;
  for(const k of sides)$(k+'Choice').value=String(v.padding[k]??'inherit');
  for(const k of ['prompt','seed','fit','shape','seconds'])$(k).value=v[k];
  for(const k of ['start','end'])$(k).value=asSeconds(v[k]);
  $('silent').hidden=v.audio_mode==='file';$('sound').hidden=!$('silent').hidden;
  $('tiled').checked=!!v.tiled;
  $('guide').hidden=v.mode!=='flf2v';$('guideMemory').checked=v.mode==='flf2v'&&v.guide_memory!==false;
  refs=v.reference_files||[];$('refEnabled').checked=v.reference.enabled;
  $('refFile').replaceChildren(new Option(v.reference.name,v.reference.name));portraits();
  for(const k of ['msr1','msr2','lora','guidance'])$(k).value=v.reference[k];
  const c=current();c.engine_choice=v.engine;c.method_choice=v.method;c.padding=v.padding;
  c.portrait=v.reference.enabled?v.reference.name:'';
  if(!c.issue||c.issue==='portrait')c.issue=v.reference.enabled&&!refs.includes(v.reference.name)?'portrait':'';
}
async function thumbnails(){
  const id=++thumbnailEpoch;
  $('images').replaceChildren();
  if(!hasScene()||batch||session||finished)return;
  if(tab!=='one'&&viewer.files(selected).length)return;
  for(const [path,label] of [[scene.image,'開始画像|Start'],[scene.end_image,'終了画像|End']]){
    if(tab!=='one'&&path!==scene.image)continue;
    if(!path||id!==thumbnailEpoch||state.busy||batch)continue;
    const b=text('button',''),img=document.createElement('img'),caption=text('span',t(label));
    caption.dataset.t=label;img.alt='';b.append(img,caption);b.disabled=true;$('images').append(b);
    try{
      const data=await call('image_thumbnail',{path});
      if(id!==thumbnailEpoch)return;
      img.src=data.src;b.disabled=false;b.onclick=()=>viewer.still(data.src,label);
      if(path===scene.image)viewer.poster(data.src);
    }catch{b.title=path;}
  }
}
async function selectCut(id,reset=false,keepVideo=false){
  const c=cuts.find(x=>x.id===id);
  if(!c)return;
  if(!batch&&!keepVideo)viewer.cancelPending();
  if(reset){clearTimeout(saveTimer);await writing;}else await saveDraft();
  const v=c.ready&&(reset||c.issue!=='draft')?await call(reset?'mv_reset_scene':'mv_scene',{folder,cut_id:id}):null;
  const changed=selected!==id;
  if(changed)queueStart='';
  selected=id;fillScene(v);
  if(reset){current().issue=framePlan(c.seconds,c.padding).total>720?'padding':'';current().run_seconds=current().seconds;drawCuts();}
  if(changed)$('fixPortrait').value=$('fixPortrait').dataset.previous='';
  if(changed||reset)details=detailTabs.one=detailTabs.face=false;
  markCut(true);drawSources(reset&&!changed);
  if(!batch&&!keepVideo)viewer.align(id,source()?.name);
  layout();
  if(!batch&&!keepVideo)void thumbnails();
}
async function listCuts(){
  const info=await call('mv_cuts',{folder});
  cuts=info.cuts;refs=info.reference_files||[];defaultMethod=info.method_default;defaultEngine=info.engine_default;defaultPads=info.padding_default;
  setChoices();portraits();drawCuts();
}
async function project(next,refresh=false){
  const old=folder,cut=selected;
  try{await saveDraft();}catch(e){$('mvProject').value=folder;throw e;}
  if(refresh){
    const projects=await call('mv_projects');
    const valid=projects.filter(p=>!p.error);
    next=valid.some(p=>p.folder===next)?next:valid.length===1?valid[0].folder:'';
    options($('mvProject'),[['',t('作品を選択|Select project')],...projects.map(p=>[p.folder,p.title+(p.error?' · '+p.error:'')])],next);
    projects.forEach((p,i)=>$('mvProject').options[i+1].disabled=!!p.error);
  }
  const changed=next!==old;
  viewer.clear();fillScene(null);folder=next;cuts=[];selected='';refs=[];
  if(changed){
    diagnostics.clear();
    queueStart='';result=pending=batchSummary=null;defaultEngine='LTX25';defaultMethod='8plus3';$('mvRedo').checked=false;
    defaultPads={pre:0,post:0};$('fixPortrait').value='';$('fixPrompt').value=repairPrompt;
    for(const el of all('#faceDetails input'))el.value=el.defaultValue;
    $('fixInterval').value='16';$('fixDenoise').value='1';
  }
  setChoices();drawCuts();drawSources(false);portraits();layout();
  if(!folder)return;
  await listCuts();
  const c=(!changed&&cuts.find(c=>c.id===cut))||cuts.find(c=>c.ready)||cuts[0];
  if(c)await selectCut(c.id);
  void viewer.refresh(false);
}

const repairPrompt=__DEFAULT_PROMPT__;
function source(){return viewer.files(selected).find(f=>f.name===$('fixTake').value);}
function repaired(){
  return result?.folder===folder&&result.source===source()?.name?viewer.files(selected).find(f=>f.name===result.name):null;
}
function drawSources(keep=false,prefer=''){
  const files=viewer.files(selected),take=$('fixTake'),old=take.value;
  options(take,files.map(f=>[f.name,labelTake(f)]),prefer||(keep?old:''));
  const file=source();
  if(!keep||!file||file.name!==old)$('fixEngine').value=file?.model||defaultEngine;
  $('fixSource').textContent=file?.name||t('このカットのテイクはありません。|No takes for this cut.');
  take.disabled=occupied()||!file;
}
function repairValues(){
  if(!source())throw Error(t('テイクを選択してください|Select a take'));
  if($('fixPortrait').value&&!refs.includes($('fixPortrait').value))throw Error(t('本人参照を選び直してください。|Reselect the identity image.'));
  const v={folder,cut:selected,source:source().name,engine:$('fixEngine').value,
    portrait:$('fixPortrait').value,prompt:$('fixPrompt').value};
  for(const key of ['Interval','Confidence','Strength','Padding','Denoise']){
    const el=$('fix'+key);
    if(!el.value||(el.type==='number'&&!validNumber(el))){
      details=true;layout();el.focus();
      throw Error(t('補修の詳細を確認 · |Check repair details · ')+fieldLabel(el));
    }
    v[key.toLowerCase()]=Number(el.value);
  }
  return v;
}
const phases={preparing:'入力準備|Inputs',restarting:'再起動|Restart',loading:'モデル読込|Model load',text:'テキスト処理|Text',
 pass1:'第1パス|Pass 1',upscale:'拡大|Upscale',pass2:'第2パス|Pass 2',decode:'映像復号|Decode',encode:'MP4出力|Encode',
 finalize:'MP4仕上げ|Finalize',fix_image:'追跡・顔補修|Track / redraw',fix_motion:'動きの復元|Restore motion',saving:'保存|Save'};
function metrics(){
  const rows=Object.entries(runInfo().performance?.phases||{}),mem=state.current_memory;
  const pane=$('phaseScroll'),atEnd=pane.scrollHeight-pane.clientHeight-pane.scrollTop<=2;
  function metric(name,time,gpu,ram){
    const row=document.createElement('tr');
    for(const value of [name,time==null?'—':time.toFixed(1),number(gpu),number(ram)])row.append(text('td',value));
    return row;
  }
  const peak=key=>{
    const data=rows.map(([,r])=>r[key]).filter(Number.isFinite);return data.length?Math.max(...data):null;
  };
  $('phases').replaceChildren(...rows.map(([key,r])=>metric(t(phases[key]||key),r.seconds,r.peak_gpu_used_mib,r.peak_ram_used_mib)));
  $('totals').replaceChildren(metric(t('合計・最大|Total / peak'),rows.length?rows.reduce((s,[,r])=>s+r.seconds,0):null,
    peak('peak_gpu_used_mib'),peak('peak_ram_used_mib')),metric(t('現在|Current'),null,mem?.gpu_used_mib,mem?.ram_used_mib));
  if(atEnd)pane.scrollTop=pane.scrollHeight;
}
let lastLog='',lastLogStatus='',logBusy=false;
function scrollLog(){
  const log=$('logs');
  if(follow)log.scrollTop=log.scrollHeight;
  $('follow').textContent=follow?t('自動追従中|Following'):t('末尾に戻る|Jump to end');
  $('follow').disabled=follow;
}
function updateLog(value,status=''){
  if(typeof value!=='string'||!follow||tab!=='monitor'||session)return;
  const visible=value.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g,'').replace(/\r\n?/g,'\n');
  const message={
    offline:'UI確認用のため、ComfyUIに接続していません。|UI preview only. ComfyUI is not connected.',
    unavailable:'接続先のComfyUIからシステムログを取得できません。|Cannot retrieve the system log from the connected ComfyUI.',
    empty:'ComfyUIのログはまだありません。|ComfyUI has no log entries yet.'
  }[status];
  lastLog=visible;lastLogStatus=status;
  const content=message?t(message):visible||t('ログ待機中…|Waiting for log…');
  if(content!==$('logs').textContent){
    $('logs').textContent=content;scrollLog();
  }
}
async function readLog(){
  if(finished||logBusy||!follow||tab!=='monitor'||session)return;
  logBusy=true;
  try{
    const reply=await call('logs');
    diagnostics.captureLog(reply.text,reply.log_status,reply.cuda_recoveries);
    updateLog(reply.text,reply.log_status);
  }catch(e){$('logs').textContent=e.message;}
  finally{logBusy=false;}
}
$('logs').onscroll=()=>{
  const l=$('logs'),atEnd=l.scrollHeight-l.clientHeight-l.scrollTop<=4;
  if(atEnd===follow||!l.clientHeight)return;
  follow=atEnd;scrollLog();if(follow)void readLog();
};
$('follow').onclick=()=>{follow=true;scrollLog();void readLog();};
function showState(){
  const mem=state.current_memory,job=state.workspace_job;
  const metric=v=>v==null?'—':(v/1024).toFixed(1)+' GiB';
  $('memory').textContent='GPU '+metric(mem?.gpu_used_mib)+'　RAM '+metric(mem?.ram_used_mib)+(tab==='monitor'?' ▾':' ▴');
  $('lastSeed').textContent=t('前回のSeed · |Previous seed · ')+(runInfo().last_seed??'—');
  const message=state.message||t('待機中|Ready');
  const parts=message.match(/^(.+?) \/ ([A-Za-z].*)$/);
  const localized=parts?parts[root.lang==='ja'?1:2]:message;
  const active=batch?.cut||(state.busy&&['generate','repair'].includes(state.operation)?job?.cut:'');
  const status=batch?[t('保存済み |Saved ')+batch.saved+'/'+batch.items.length,
    batch.drain&&(batch.repeat?t('停止予約済み|Stopping after take'):t('停止予約済み|Stopping after cut'))]:[];
  const summary=state.operation==='repair'&&state.repair_file&&!state.busy&&!state.error
    ?t('補修を保存しました|Repaired take saved'):localized;
  status.push(active,stopping?t('中止処理中…|Cancelling…'):submitting?t('受付中…|Starting…'):summary,
    !submitting&&state.elapsed!=null&&stamp(state.elapsed));
  $('status').textContent=status.filter(Boolean).join(' · ');
  const fraction=message.match(/(\d+)\s*\/\s*(\d+)\s*$/);
  const meter=root.querySelector('.track');
  meter.hidden=!state.busy||!fraction||!Number(fraction[2]);
  if(!meter.hidden)meter.firstElementChild.style.width=Math.min(100,100*Number(fraction[1])/Number(fraction[2]))+'%';
  if(tab==='monitor'){metrics();heading();scrollLog();}
  if(batch)$('queueHint').textContent=batchInfo();
  controls();
}
async function sample(){
  const token=epoch;
  const s=await call('status',{memory:true,logs:tab==='monitor'&&!session&&follow});
  if(token!==epoch||!root.isConnected)return;
  const newError=s.error!==state.error||state.busy;
  const oldCut=progressId();
  state=s;finished=s.phase==='finished';
  diagnostics.sample(s);
  if(timedJob(s))lastRun={workspace_job:s.workspace_job,elapsed:s.elapsed,performance:s.performance,last_seed:s.last_seed,busy:s.busy};
  if(progressId()!==oldCut||newError)drawCuts();
  if(!s.busy)stopping=false;
  updateLog(s.log_tail,s.log_status);showState();
  if(s.error&&!s.busy&&newError)notice(s.error,true);
  return s;
}
function schedule(){
  clearTimeout(idleTimer);
  if(finished||!root.isConnected||lock)return;
  idleTimer=setTimeout(async()=>{
    if(lock||!root.isConnected)return;
    const wasBusy=!!state.busy;
    try{
      const s=await sample();
      if(s&&!s.busy&&!retry()&&(wasBusy||!$('mvProject').options.length)){
        await exclusive(()=>project(folder,true),false);
      }
    }catch(e){notice(e.message,true);}
    schedule();
  },state.busy||tab==='monitor'?1800:3500);
}
async function exclusive(fn,clear=true){
  if(lock||state.busy||finished)return;
  lock=true;++epoch;clearTimeout(idleTimer);
  if(clear)notice();controls();
  try{await fn();}
  catch(e){
    $('mvCut').value=selected;$('mvProject').value=folder;
    if(invalidField()&&e.message.startsWith(selected+' · ')){go('one');details=true;}
    notice(e.message,true);
  }finally{lock=false;submitting=false;if(!state.busy)stopping=false;layout();schedule();}
}
async function dispatch(action,payload){
  if(!root.isConnected||batch?.cancel)return false;
  diagnostics.start(action,payload);
  submitting=true;showState();
  try{await call(action,payload);}
  catch(e){
    // A lost acknowledgement must not cause a second submission.
    try{await sample();}catch{}
    throw e;
  }finally{submitting=false;}
  while(root.isConnected){
    const s=await sample();
    if(!s)return false;
    if(!s.busy){
      if(s.error||s.phase==='cancelled'||retry())return false;
      if(action==='mv_generate'&&(s.mv_cut_id!==payload.mv_context.cut_id||s.phase!=='complete'||!s.result?.video_saved)){
        throw Error(t('保存完了を確認できません。|Could not confirm the saved take.'));
      }
      return true;
    }
    await sleep(1500);
  }
  return false;
}
function validateGeneration(v){
  const bad=invalidField(),length=v.prompt.trim().length;
  if(bad)throw Error(selected+' · '+t('1カット → 詳細で確認 · |Single → Details · ')+fieldLabel(bad));
  if(framePlan(v.audio_mode==='file'?+v.end-+v.start:+v.seconds,v.padding).total>720){
    if(!batch){go('one');details=true;}
    throw Error(selected+' · '+issueLabel('padding'));
  }
  const issue=!length||length>12000?'prompt':v.reference.enabled&&!refs.includes(v.reference.name)?'portrait':'';
  if(issue){
    if(!batch){go('one');details=false;}
    throw Error(selected+' · '+issueLabel(issue));
  }
}
async function beginBatch(){
  await listCuts();
  const items=ordered();
  if(!items.length){notice(t('対象のカットがありません。|No eligible cuts.'));return;}
  const bad=items.find(problem);
  if(bad)throw Error(bad.id+' · '+issueLabel(problem(bad)));
  pending=null;
  return runSeries(items);
}
function repeatCut(v,n){
  const max=Number.MAX_SAFE_INTEGER-(n-1);
  if(Number(v.seed)>max){
    go('one');details=true;
    throw Error(selected+' · '+n+t('回生成するには、Seedを次の値以下にしてください · | takes require a starting seed no higher than ')+max);
  }
  $('takeCount').value='1';
  return runSeries(Array(n).fill(current()),v);
}
function markSaved(id){
  if(!pending?.includes(id))return;
  pending=pending.filter(key=>key!==id);if(!pending.length)pending=null;
  if(batchSummary&&!batchSummary.repeat)batchSummary.saved++;
}
async function runSeries(items,settings=null){
  // A repeat run uses one snapshot, even when started on the previewed cut.
  // Only a normal batch loads other cuts or creates a resumable cut list.
  const repeat=!!settings;
  batch={items,repeat,cut:'',saved:0,takes:new Map(),drain:false,cancel:false,start:Date.now()};
  batchSummary=null;
  viewer.startBatch();
  let latest='';
  try{
    for(const [i,c] of items.entries()){
      if(batch.drain||batch.cancel||!root.isConnected)break;
      batch.cut=c.id;drawCuts();layout();
      let v;
      if(repeat){
        const seed=Number(settings.seed);
        v={...settings,seed:seed===-1?'-1':String(seed+i)};
      }else{
        await selectCut(c.id);
        if(batch.cancel||!root.isConnected)break;
        v=values();validateGeneration(v);
      }
      if(!await dispatch('mv_generate',v))break;
      latest=state.result.drive?.split(/[\\/]/).pop();
      batch.saved++;current().completed=true;current().media_changed=false;drawCuts();
      const entry=state.result.preview_take;
      if(repeat)markSaved(c.id);
      if(entry)batch.takes.set(i,{name:entry.name,take:entry.take});
      viewer.savedTake(c,entry);
    }
    if(!state.error)notice((batch.cancel||batch.drain?t('停止 · |Stopped · '):'')+
      (repeat?t('テイク保存済み |Takes saved '):t('バッチ保存済み |Batch saved '))+batch.saved+'/'+items.length);
  }finally{
    if(!repeat){
      const remaining=items.slice(batch.saved).map(c=>c.id);
      pending=remaining.length?remaining:null;
    }
    batchSummary={...batch,end:Date.now()};
    const prefer=batch.saved&&items[batch.saved-1].id===selected?latest:'';
    batch=null;drawCuts();
    if(!state.busy&&!retry()&&root.isConnected){
      await listCuts();void thumbnails();viewer.endBatch(prefer);
    }
  }
}
async function run(action){
  if(['repair','repair_retry','retry_save'].includes(action)){
    const error=await optionalDraft();
    if(error)notice(error,true);
  }else await saveDraft();
  viewer.pause();releaseAudio();
  if(action==='batch')return beginBatch();
  if(action==='mv_generate'||action==='repair')batchSummary=null;
  let v={};
  if(action==='mv_generate'||action==='preview'){
    v=values();
    if(action==='mv_generate'){
      validateGeneration(v);
      const n=Number($('takeCount').value);
      if(n>1)return repeatCut(v,n);
    }else v.method=activeMethod();
  }
  if(action==='repair')v=repairValues();
  if(!await dispatch(action,v))return;
  if(action==='preview'){
    const clip=state.result;
    if(clip?.files?.audio){
      const data=await LTX25Download.create(call,()=>{}).fetch('audio',clip.id);
      audioUrl=URL.createObjectURL(data.blob);$('audio').src=audioUrl;$('audio').hidden=false;
    }
    return;
  }
  if(action==='repair'||action==='repair_retry'){
    result={folder:state.workspace_job.folder,source:state.workspace_job.source,name:state.repair_file};
  }
  if(['mv_generate','retry_save'].includes(action))markSaved(state.mv_cut_id);
  if(action==='retry_save'&&batchSummary?.repeat&&batchSummary.cut===state.mv_cut_id)batchSummary.saved++;
  if(!folder){await project('',true);return;}
  await listCuts();
  void viewer.refresh(false,action==='repair'||action==='repair_retry'?result.source:state.result?.drive?.split(/[\\/]/).pop());
}
$('cancel').onclick=async()=>{
  if(batch)batch.cancel=true;
  stopping=true;showState();
  try{
    if(submitting||(state.busy&&state.phase!=='saving'))await call('cancel');
  }catch(e){stopping=false;notice(e.message,true);}
  finally{if(!state.busy&&!submitting)stopping=false;showState();}
};
$('mvDrain').onclick=()=>{if(batch){batch.drain=!batch.drain;showState();}};
$('run').onclick=()=>{
  if(tab==='monitor'){go(previous);return;}
  const action=tab==='face'?'repair':tab==='batch'?'batch':'mv_generate';
  void exclusive(()=>run(action));
};
$('retry').onclick=()=>exclusive(()=>run(retry()));
$('listen').onclick=()=>exclusive(()=>run('preview'));
$('memory').onclick=()=>go(tab==='monitor'?previous:'monitor');
$('mobilePreview').onclick=()=>{
  if(!root.classList.toggle('watch')){viewer.pause();$('audio').pause();}
  layout();
};
for(const b of all('[data-tab]'))b.onclick=()=>{
  if(b.dataset.tab==='face')return viewer.toFace();
  if(b.dataset.tab==='batch'&&queueStart&&!occupied()){
    return exclusive(async()=>{await selectCut(queueStart);queueStart='';go('batch');});
  }
  go(b.dataset.tab);
};
$('more').onclick=()=>{details=!details;layout();};
$('manage').onclick=()=>{viewer.pause();$('audio').pause();session=true;layout();};
$('back').onclick=()=>{session=false;layout();};
$('restart').onclick=()=>exclusive(async()=>{
  const error=await optionalDraft();if(error)notice(error,true);
  await dispatch('restart',{});
});
$('finish').onclick=()=>exclusive(async()=>{
  const error=await optionalDraft();
  viewer.clear();releaseAudio();await call('finish');finished=true;session=false;
  if(error)notice(t('未保存の下書きがあります · |Unsaved edits · ')+error,true);
  state={phase:'finished',message:t('保存完了。ランタイムを接続解除して削除してください。|Saved. Disconnect and delete the runtime.')};
});
$('language').onchange=localize;
$('mvRefresh').onclick=()=>exclusive(()=>project(folder,true));
$('mvProject').onchange=()=>exclusive(()=>project($('mvProject').value));
function choose(id){
  void exclusive(async()=>{await selectCut(id);if(tab==='monitor')go(previous);});
}
$('mvCut').onchange=()=>choose($('mvCut').value);
$('cutList').onclick=e=>{const b=e.target.closest('[data-cut]');if(b&&!b.disabled)choose(b.dataset.cut);};
for(const [id,delta] of [['prev',-1],['next',1]])$(id).onclick=()=>choose(cuts[cuts.indexOf(current())+delta].id);
$('mvNext').onclick=()=>exclusive(async()=>{
  await listCuts();
  const start=cuts.indexOf(current())+1,c=[...cuts.slice(start),...cuts.slice(0,start)].find(c=>c.ready&&!c.completed);
  if(c){await selectCut(c.id);if(tab==='monitor')go(previous);}
  else notice(t('未生成のカットはありません。|No pending cuts.'));
});
$('mvReset').onclick=$('resetBroken').onclick=()=>exclusive(()=>selectCut(selected,true));
$('newBatch').onclick=()=>{pending=batchSummary=null;notice();layout();};
for(const b of all('[data-count]'))b.onclick=()=>{limit=count(b);layout();};
$('mvWrap').onchange=$('mvRedo').onchange=layout;
$('engineDefault').onchange=()=>exclusive(async()=>{
  try{defaultEngine=await call('engine_default',{folder,engine:$('engineDefault').value});}
  finally{setChoices();}
});
$('methodDefault').onchange=()=>exclusive(async()=>{
  try{defaultMethod=await call('mv_method_default',{folder,method:$('methodDefault').value});}
  finally{setChoices();}
});
for(const k of sides)$(k+'Default').onchange=()=>exclusive(async()=>{
  try{
    const padding={...defaultPads,[k]:Number($(k+'Default').value)};
    defaultPads=await call('padding_default',{folder,padding});
    for(const c of cuts)if(!c.issue||c.issue==='padding'){
      c.issue=framePlan(c.run_seconds??c.seconds,c.padding).total>720?'padding':'';
    }
    drawCuts();
  }finally{setChoices();}
});
for(const el of all('[data-field]')){
  if(el.tagName==='BUTTON')continue;
  if(el.tagName==='TEXTAREA'||el.type==='number')el.oninput=edited;else el.onchange=edited;
}
$('fixTake').onchange=()=>{drawSources(false,$('fixTake').value);viewer.align(selected,source()?.name,true);heading();controls();};
function refreshPortraits(files){
  refs=files;
  for(const id of ['refThumb','fixThumb'])$(id).dataset.key='';
  portraits();
  for(const c of cuts){
    if(c.portrait&&(!c.issue||c.issue==='portrait'))c.issue=refs.includes(c.portrait)?'':'portrait';
  }
  drawCuts();
}
$('fixRefresh').onclick=$('refRefresh').onclick=()=>exclusive(async()=>{
  refreshPortraits(await call('portraits',{folder}));
});
$('refFile').onchange=$('fixPortrait').onchange=event=>{
  const picker=event.target;
  if(picker.value===':pc'||picker.value===':project'){
    const projectImage=picker.value===':project';
    picker.value=picker.dataset.previous||'';
    if(projectImage)imageEditor.openPortrait(picker);
    else imageEditor.pickPortrait(picker);
    return;
  }
  picker.dataset.previous=picker.value;
  if(picker.id==='refFile')edited(event);
  else portraitPreview();
};
$('fixPrompt').value=repairPrompt;
// INSERT VIEWER
// INSERT DIAGNOSTICS
localize();
void exclusive(async()=>{await sample();if(!state.busy&&!retry())await project('',true);});
window.addEventListener('pagehide',()=>{clearTimeout(saveTimer);clearTimeout(idleTimer);viewer.clear();releaseAudio();},{once:true});
})();
