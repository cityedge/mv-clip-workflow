import '../browser_editor/recent-folder.js';
import {validate,accepts,ready,needed,mediaFolder} from './contract.js';
import {readJSON,scanProject,choosePlan,matchAssets,organize,initialFolder,loadExisting,optional,reusable} from './files.js';
import {createSequencePreview} from './sequence-preview.js';
const $=id=>document.getElementById(id);
const recentFolder=new globalThis.MVRecentFolder({databaseName:'mv-clip-prep-preferences',pickerId:'mv-clip-prep-project'});
let pickerReady=false;
const words={
 ja:{heading:'Colab用の素材を整理',intro:'企画JSONと素材を照合し、作品フォルダーへ移動します。',open:'プロジェクトフォルダーを開く',refresh:'再確認',folder:'MVフォルダー名',id:'素材ID',expected:'必要なファイル',selected:'使用するファイル',state:'状態',preview:'確認',cuts:'カット',section:'セクション / 内容',time:'時間（秒）',mode:'モード',move:'確認した素材を移動',moveHelp:'移動先への保存と照合後に、元のファイルを削除します。',help:'使い方',instructions:'プロジェクトの親フォルダーを開きます。展開したサブフォルダー内の mv-video-plan.json、画像、音源も検索します。企画JSONの内容が異なる場合は使用するパスを選びます。Drive用の作品フォルダーは開いたフォルダーの直下に作成します。同名候補は相対パスで選べます。直下を優先し、新形式で直下にない場合は選択したJSONと同じ場所の images/・references/・audio/ を優先します。同じ参照IDは1回だけ移動します。ただし、連番付きの名前で複数候補がすべてサブフォルダー内にある場合は手動で選びます。準備できたカットだけでも進められます。作成されたMVフォルダー全体を、Driveのマイドライブ / LTX25_Colab へアップロードしてください。整理を再開するときも元のプロジェクトフォルダーを開きます。',close:'閉じる',choose:'選択してください',unknown:'元ファイル名未確認',matched:'対応済み',missing:'不足',prepared:'準備済み',idle:'プロジェクトフォルダーを開いてください。',unsupported:'このアプリはPC版ChromeまたはEdgeで開いてください。',working:'照合・移動中：',done:'整理しました。アップロードするフォルダー：',retained:'元ファイルが残っています（保存先は照合済み）：',stored:'配置済み',empty:'mv-video-plan.json が見つかりません。',busy:'処理中です。画面を閉じないでください。'},
 en:{heading:'Prepare media for Colab',intro:'Match your plan to local media, then move it into an MV folder.',open:'Open project folder',refresh:'Check again',folder:'MV folder name',id:'Asset ID',expected:'Expected file',selected:'Use file',state:'Status',preview:'Preview',cuts:'Cuts',section:'Section / Description',time:'Time (seconds)',mode:'Mode',move:'Move matched media',moveHelp:'Originals are deleted only after the saved copies are verified.',help:'How to use',instructions:'Open the project root. Plans and media in extracted subfolders are included. Choose a plan if the files differ. The Drive folder is created directly inside the selected project root. Duplicate names show relative paths. Root files have priority. New plans then prefer images/, references/ and audio/ beside the selected JSON. Each shared portrait is moved once. For numbered filenames with multiple candidates only in subfolders, choose a file manually. You may continue with ready cuts while others are missing. Upload the entire resulting MV folder to My Drive / LTX25_Colab. To resume, open the original parent project folder again.',close:'Close',choose:'Select a file',unknown:'Original filename unknown',matched:'Matched',missing:'Missing',prepared:'Ready',idle:'Open your project folder.',unsupported:'Open this app in desktop Chrome or Edge.',working:'Verifying / moving: ',done:'Prepared. Upload this folder: ',retained:'Originals retained (destination verified): ',stored:'Already placed',empty:'mv-video-plan.json was not found.',busy:'Processing. Keep this page open.'}
};
Object.assign(words.ja, {
  guide:'利用ガイド・ダウンロード',
  sequencePreview:'本編プレビュー', playback:'再生', pause:'一時停止', missingFrame:'画像なし', silentPreview:'音源なし・無音で再生', audioFailed:'音源を再生できません・無音で再生',
  planFile:'使用する企画JSON', selectPlan:'内容の異なる企画JSONがあります。使用するファイルを選んでください。',
  cloudName:'添付時の表示名', multipleNumbered:'複数の候補があります。使用するファイルを選んでください。', rootCandidate:'プロジェクト直下の候補',
  suffixMatch:'添付時の連番を除いた候補（仮選択）', candidates:'ファイル名の候補',
  main:'本編', inserts:'カットイン', startFrame:'開始画像', endFrame:'終了画像',
  person:'人物参照', sharedCuts:n=>n+'カットで共有',
  referenceCount:(found,total,cuts)=>'動画用の人物参照　'+found+' / '+total+'枚　·　使用するカット '+cuts+'件',
  referenceHelp:'同じ参照IDの選択は全カットに反映されます。画像は作品の references/ に移動します。',
  referenceMissing:'人物参照が不足しています',
  incompleteRefs:(ids,count)=>'人物参照が不足しています（'+ids+'）。該当する'+count+'カットは、あとで不足画像を追加し、再度移動すると生成できます。',
  referenceAudio:'共通音源', silent:'音源なし', seconds:'秒', other:'未使用の素材',
  prompt:'動画プロンプト', play:'試聴', sceneReady:'準備済み', emptyImage:'画像未指定'
});
Object.assign(words.en, {
  guide:'User guide & downloads',
  sequencePreview:'Main sequence preview', playback:'Play', pause:'Pause', missingFrame:'Image unavailable', silentPreview:'No audio · silent playback', audioFailed:'Audio unavailable · silent playback',
  planFile:'Plan JSON to use', selectPlan:'Different plan files were found. Choose the plan to use.',
  cloudName:'Upload name', multipleNumbered:'Multiple candidates found. Choose the file to use.', rootCandidate:'Project root candidate',
  suffixMatch:'Suggested match without the upload number', candidates:'Matching names',
  main:'Main sequence', inserts:'Cut-ins', startFrame:'Starting image', endFrame:'Ending image',
  person:'Person reference', sharedCuts:n=>'Shared by '+n+' cuts',
  referenceCount:(found,total,cuts)=>'Video references　'+found+' / '+total+' images　·　'+cuts+' cuts',
  referenceHelp:'Changing a reference updates every cut using that ID. Portraits move to references/ in the MV folder.',
  referenceMissing:'Missing person reference',
  incompleteRefs:(ids,count)=>'Missing portraits ('+ids+') affect '+count+' cuts. Add the images and run Move matched media again.',
  referenceAudio:'Shared audio', silent:'No audio', seconds:'s', other:'Unused assets',
  prompt:'Video prompt', play:'Listen', sceneReady:'Ready', emptyImage:'No image selected'
});
let lang='ja',root=null,plan=null,files=new Map(),matched=new Map(),stored=new Map(),busy=false,url=null;
let byName = new Map();
let suggestions = new Map();
let requestedPlan='', activePlanPath='';
const t=k=>words[lang][k];
const status=s=>$('status').textContent=s;
const sourceFor=id=>files.get(matched.get(id)) || stored.get(id);
const sequencePreview=createSequencePreview($('sequence-preview'),sourceFor,t);
let assetsById=new Map();
const referenceUses=new Map();
function element(tag, className='', value=''){
  const node=document.createElement(tag);
  node.className=className;
  node.textContent=value;
  return node;
}
function lock(on){
  busy=on;
  $('refresh').disabled=on || !root;
  $('folder').disabled=on || !activePlanPath;
  $('move').disabled=on || !plan;
  $('planPath').disabled=on;
  $('language').disabled=on;
  $('open').disabled=on || !pickerReady || !window.showDirectoryPicker;
  $('storyboard').querySelectorAll('select').forEach(select=>select.disabled=on);
  $('storyboard').querySelectorAll('button[data-asset]').forEach(button=>{
    button.disabled=on || !sourceFor(button.dataset.asset);
  });
}

// Read only the frames near the viewport. Discard old URLs on scroll, remap or reopen.
const thumbState=new Map();
function clearThumb(image){
  const state=thumbState.get(image);
  if(state?.url) URL.revokeObjectURL(state.url);
  thumbState.delete(image);
  image.removeAttribute('src');
  image.hidden=true;
}
async function loadThumb(image){
  const handle=sourceFor(image.dataset.asset);
  if(handle && thumbState.get(image)?.handle===handle) return;
  clearThumb(image);
  if(!handle)return;
  const state={handle};
  thumbState.set(image,state);
  try{
    const file=await handle.getFile();
    if(thumbState.get(image)!==state)return;
    state.url=URL.createObjectURL(file);
    image.src=state.url;
    image.hidden=false;
  }catch{if(thumbState.get(image)===state)clearThumb(image);}
}
const observer=new IntersectionObserver(entries=>{
  for(const entry of entries){
    const image=entry.target.querySelector('img');
    if(entry.isIntersecting && image.isConnected) void loadThumb(image);
    else clearThumb(image);
  }
},{rootMargin:'180px'});

function assetControl(asset,role){
  const box=element('div','asset');
  box.dataset.assetId=asset.id;
  const isAudio=asset.kind==='audio';
  const portrait=asset.kind==='reference';
  if(portrait)box.classList.add('reference');
  const button=element('button',isAudio?'listen':'thumbnail');
  button.type='button';
  button.dataset.asset=asset.id;
  button.onclick=()=>preview(asset);
  button.setAttribute('aria-label',t('preview')+' · '+role+' · '+asset.id);
  if(!isAudio){
    const image=element('img');
    image.alt='';
    image.hidden=true;
    image.dataset.asset=asset.id;
    image.onerror=()=>{image.hidden=true;};
    button.append(element('span','thumb-caption',t('preview')),image);
    observer.observe(button);
  }else button.textContent=t('play');
  const body=element('div','asset-fields');
  const title=element('div','asset-title');
  title.append(element('strong','',role),element('small','asset-state'));
  const expected=element('small','muted',asset.id+' · '+(asset.filename||
    (asset.filename_hint ? t('cloudName')+' · '+asset.filename_hint : t('unknown'))));
  const uses=referenceUses.get(asset.id);
  if(uses?.length>1){
    const shared=element('small','shared-reference',t('sharedCuts')(uses.length));
    shared.title=uses.join(', ');
    title.append(shared);
  }
  const select=element('select');
  select.setAttribute('aria-label',asset.id);
  select.add(new Option(stored.has(asset.id)?t('stored')+' · '+stored.get(asset.id).name:t('choose'),''));
  const suggestion=suggestions.get(asset.id);
  const candidates=new Set(suggestion?.paths);
  if(candidates.size){
    const group=element('optgroup');
    group.label=t('candidates');
    for(const path of candidates) group.append(new Option(path.includes('/')?path:'./'+path,path));
    select.append(group);
  }
  for(const [name,paths] of byName){
    if(!accepts(asset.kind,name)) continue;
    for(const path of paths){
      if(candidates.has(path)) continue;
      const label=paths.length===1?name:(path.includes('/')?path:'./'+name);
      select.add(new Option(label,path));
    }
  }
  select.onchange=()=>{
    if(select.value) matched.set(asset.id,select.value);
    else matched.delete(asset.id);
    syncSelections();
  };
  body.append(title,expected,select);
  box.append(button,body);
  return box;
}

function scene(cut){
  const card=element('article','scene');
  card.dataset.cut=cut.id;
  const head=element('div','scene-head');
  const info=element('div');
  info.append(element('div','scene-meta',[cut.id,cut.section,cut.mode.toUpperCase()].filter(Boolean).join('  ·  ')),
              element('h3','',cut.label));
  const timing=cut.kind==='main'?cut.start+'–'+cut.end+' '+t('seconds')+' · '+cut.seconds+' '+t('seconds'):cut.seconds+' '+t('seconds');
  const side=element('div','scene-side');
  side.append(element('span','',timing),element('span','scene-state'));
  head.append(info,side);
  const frames=element('div','frames');
  frames.append(assetControl(assetsById.get(cut.start_image),t('startFrame')));
  if(cut.end_image) frames.append(assetControl(assetsById.get(cut.end_image),t('endFrame')));
  if(cut.reference_image) frames.append(assetControl(assetsById.get(cut.reference_image),t('person')));
  const footer=element('div','scene-foot');
  if(cut.audio_mode==='file'){
    const audio=element('a','audio-ref');
    audio.href='#shared-audio';
    footer.append(audio);
  }else footer.append(element('span','muted',t('silent')));
  const prompt=element('details','scene-prompt');
  prompt.append(element('summary','',t('prompt')),element('p','',cut.prompt));
  footer.append(prompt);
  card.append(head,frames,footer);
  return card;
}
function syncSelections(){
  const available=new Set([...stored.keys(),...matched.keys()]);
  const board=$('storyboard');
  if(referenceUses.size){
    const missing=[...referenceUses.keys()].filter(id=>!available.has(id));
    const found=referenceUses.size-missing.length;
    const count=$('reference-count');
    count.textContent=t('referenceCount')(found,referenceUses.size,plan.cuts.filter(c=>c.reference_image).length);
    count.classList.toggle('missing',missing.length>0);
    const warning=$('reference-warning');
    warning.hidden=!missing.length;
    warning.textContent=missing.length?t('incompleteRefs')(missing.join(', '),missing.reduce((n,id)=>n+referenceUses.get(id).length,0)):'';
  }
  for(const box of board.querySelectorAll('.asset')){
    const id=box.dataset.assetId;
    box.querySelector('select').value=matched.get(id)||'';
    const state=box.querySelector('.asset-state');
    state.classList.toggle('missing',!available.has(id));
    const suggestion=suggestions.get(id);
    let label=matched.has(id)?'matched':stored.has(id)?'stored':'missing';
    if(suggestion?.state==='multipleNumbered'){
      if(label==='missing') label='multipleNumbered';
      if(label==='matched' && matched.get(id)===suggestion.rootPath) label='rootCandidate';
    }
    if(label==='matched' && suggestion?.state==='suffixMatch' && suggestion.paths.includes(matched.get(id))) label='suffixMatch';
    state.textContent=t(label);
    const image=box.querySelector('img');
    if(image)box.querySelector('.thumb-caption').textContent=t(available.has(id)?'preview':'emptyImage');
    if(image && thumbState.has(image))void loadThumb(image);
    else if(image){observer.unobserve(image.parentElement);observer.observe(image.parentElement);}
  }
  const audio=assetsById.get(plan.audio_id);
  const cards=new Map([...board.querySelectorAll('.scene')].map(card=>[card.dataset.cut,card]));
  for(const cut of plan.cuts){
    const card=cards.get(cut.id);
    const ok=ready(plan,cut,available);
    const state=card.querySelector('.scene-state');
    state.classList.toggle('missing',!ok);
    const missingPortrait=cut.reference_image&&!available.has(cut.reference_image);
    state.textContent=t(missingPortrait?'referenceMissing':ok?'sceneReady':'missing');
    const link=card.querySelector('.audio-ref');
    if(link) {
      const name=sourceFor(audio.id)?.name || audio.filename || audio.id;
      link.textContent=t('referenceAudio')+' · '+name+(available.has(audio.id)?'':' · '+t('missing'));
      link.classList.toggle('missing',!available.has(audio.id));
    }
  }
  lock(busy);
  sequencePreview.sync(plan);
}
function render(){
  document.documentElement.lang=lang;
  document.querySelectorAll('[data-t]').forEach(e=>e.textContent=t(e.dataset.t));
  const guide=document.querySelector('a[data-t="guide"]');
  if(guide) guide.href=lang==='en'?'manual.html#en':'manual.html';
  observer.disconnect();
  for(const image of thumbState.keys()) clearThumb(image);
  const board=$('storyboard');
  board.replaceChildren();
  referenceUses.clear();
  $('reference-warning').hidden=true;
  if(!plan){sequencePreview.sync(null);return;}
  assetsById=new Map(plan.assets.map(asset=>[asset.id,asset]));
  const used=new Set();
  for(const cut of plan.cuts){
    for(const id of needed(plan,cut))used.add(id);
    if(!cut.reference_image)continue;
    if(!referenceUses.has(cut.reference_image))referenceUses.set(cut.reference_image,[]);
    referenceUses.get(cut.reference_image).push(cut.id);
  }
  if(referenceUses.size){
    const summary=element('div','reference-summary');
    const count=element('strong');
    count.id='reference-count';
    count.setAttribute('aria-live','polite');
    summary.append(count,element('small','muted',t('referenceHelp')));
    board.append(summary);
  }
  if(plan.cuts.some(cut=>cut.audio_mode==='file')){
    const audio=assetControl(assetsById.get(plan.audio_id),t('referenceAudio'));
    audio.id='shared-audio';
    board.append(audio);
  }
  for(const [kind,label] of [['main','main'],['cutin','inserts']]){
    const cuts=plan.cuts.filter(cut=>cut.kind===kind);
    if(!cuts.length) continue;
    const group=element('section','sequence');
    group.append(element('h2','',t(label)+' · '+cuts.length));
    for(const cut of cuts)group.append(scene(cut));
    board.append(group);
  }
  const unused=plan.assets.filter(asset=>!used.has(asset.id));
  if(unused.length){
    const extra=element('details','unused');
    extra.append(element('summary','',t('other')+' · '+unused.length));
    for(const asset of unused)extra.append(assetControl(asset,asset.id));
    board.append(extra);
  }
  syncSelections();
}
async function preview(asset){
  try{
    sequencePreview.pause();
    if(url)URL.revokeObjectURL(url);
    url=URL.createObjectURL(await sourceFor(asset.id).getFile());
    const media=element(asset.kind==='audio'?'audio':'img');
    media.src=url;
    if(asset.kind!=='audio')media.alt=asset.id;
    else media.controls=true;
    $('media').replaceChildren(media);$('preview').showModal();
  }catch(error){status(error.message);}
}
$('close').onclick=()=>$('preview').close();$('preview').onclose=()=>{if(url)URL.revokeObjectURL(url);url=null;$('media').replaceChildren();};
async function check(reset=false){
 const previousPath=activePlanPath;
 plan=null;activePlanPath='';stored.clear();render();
 $('location').textContent=root.name;
 $('planChoice').hidden=true;
 const inventory=await scanProject(root);
 const paths=[...inventory.plans.keys()].sort();
 const path=await choosePlan(inventory.plans,requestedPlan);
 if(!inventory.plans.has(requestedPlan)) requestedPlan='';
 $('planPath').replaceChildren(new Option(t('choose'),''));
 for(const name of paths) $('planPath').add(new Option(name,name));
 $('planPath').value=path;
 $('planChoice').hidden=paths.length<2;
 if(!path){
   $('folder').value='';
   status(t(paths.length?'selectPlan':'empty'));
   return;
 }
 $('location').textContent=root.name+' / '+path;
 const nextPlan=validate(await readJSON(inventory.plans.get(path)));
 activePlanPath=path;
 if(reset||path!==previousPath||!$('folder').value)$('folder').value=await initialFolder(root,nextPlan);
 const old=await loadExisting(root,$('folder').value,nextPlan);
 const found=matchAssets(inventory,nextPlan,path);
 files=found.files; matched=found.matched; byName=found.byName; suggestions=found.suggestions;
 if(old?.p)for(const a of old.p.assets){const current=nextPlan.assets.find(x=>x.id===a.id);if(!current||!reusable(current,a))continue;const [sub,name]=a.path.split('/'),d=await optional(old.dir,sub,'directory'),f=d&&await optional(d,name);if(f&&(await f.getFile()).size===a.bytes)stored.set(a.id,f);}
 for(const a of nextPlan.assets) {
   const placed=old?.p?.assets.find(x=>x.id===a.id);
   const unfinished=old?.j?.entries?.find(e=>!e.deleted && files.has(e.source) && e.path.startsWith(mediaFolder(a.kind)+'/') &&
     (placed?.path ? reusable(a,placed) && e.path===placed.path : e.assetIds?.includes(a.id)));
   if(unfinished) matched.set(a.id,unfinished.source);
   else if(stored.has(a.id)) matched.delete(a.id);
 }
 plan=nextPlan;render();status(plan.title);
}
async function run(fn){if(busy)return;lock(true);try{await fn();}catch(e){if(e.name!=='AbortError')status(e.message);}finally{lock(false);}}
$('open').onclick=()=>run(async()=>{
  root=await recentFolder.pick();
  requestedPlan='';
  plan=null;$('folder').value='';$('location').textContent='';render();
  await check(true);
  await recentFolder.remember(root);
});
$('refresh').onclick=()=>run(()=>check());
$('planPath').onchange=()=>run(async()=>{requestedPlan=$('planPath').value;await check();});
$('folder').onchange=()=>run(()=>check());
$('move').onclick=()=>run(async()=>{
 sequencePreview.sync(null);
 try {
 const result=await navigator.locks.request('mv-clip-prep:'+plan.project_id,{ifAvailable:true},async lock=>{if(!lock)throw new Error(t('busy'));return organize(root,plan,$('folder').value,matched,name=>status(t('working')+name));});
 const destination=root.name+'/'+$('folder').value;await check();status(t('done')+destination+(result.retained.length?'\n'+t('retained')+result.retained.join(', '):''));
 } finally { sequencePreview.sync(plan); }
});
$('language').onchange=()=>{
  lang=$('language').value;render();
  if($('planPath').options.length) $('planPath').options[0].text=t('choose');
  if(!root)status(t('idle'));
  else if(!$('planChoice').hidden && !$('planPath').value)status(t('selectPlan'));
};
window.addEventListener('beforeunload',e=>{if(busy){e.preventDefault();e.returnValue='';}});
render();status(t('idle'));if(!window.showDirectoryPicker){$('open').disabled=true;status(t('unsupported'));}
recentFolder.ready.then(()=>{pickerReady=true;lock(busy);});
