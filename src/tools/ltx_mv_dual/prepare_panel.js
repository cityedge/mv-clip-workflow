(()=>{
'use strict';
const data=__DATA__,files=data.files,root=document.getElementById('mv10');
const $=id=>root.querySelector('#'+id),t=pair=>pair.split('|')[root.lang==='en'?1:0]||pair;
const groups=[
 ['ltx25','LTX 2.5','人物参照 · MSR V2|Person reference · MSR V2'],
 ['ltx23','LTX 2.3','人物参照 · Best Face ID|Person reference · Best Face ID'],
 ['repair','顔補修|Face repair','Qwen Image 2.1 Turbo'],
 ['vocals','ボーカル分離|Vocal separation','HTDemucs'],
 ['upscale','EfRLFN','アップスケール 4× · FHD / WQHD|Upscale 4× · FHD / WQHD'],
 ['liveaction','LiveActionSR Quality','アップスケール 2× · FHD / 720p|Upscale 2× · FHD / 720p']
];
const labels={
 scan:'Driveを確認中|Checking Drive',sdk:'Hugging Face の認証を準備中|Preparing Hugging Face login',
 auth:'ブラウザー承認待ち|Waiting for browser approval',access:'モデルのアクセス権を確認中|Checking access',
 fetch:'ダウンロード中|Downloading',retry:'再試行まで待機中|Waiting to retry',copy:'Driveにコピー中|Copying to Drive',
 sync:'Driveの書き込み待ち|Waiting for Drive writes',flush:'保存を確定中 · Driveの同期と接続解除を待っています|Finishing save · Waiting for Drive to sync and disconnect',
 finished:'保存完了。CPUランタイムを削除して、GPU版 11 に進めます。|Saved and disconnected. Delete the CPU runtime and open GPU 11.',
 flushError:'保存を確定できません。ランタイムを残し、Driveの空き容量と接続を確認して「保存を確定して終了」を再実行してください。|Save failed. Keep the runtime, check Drive space and connection, then retry Finish and save.',
 driveError:'Driveの接続・書き込みを確認して再実行してください。|Check Drive access and retry.',
 busy:'処理中または保存確定済みです。|Already running or finished.',
 expired:'新しいセル出力を使ってください。|Use the new cell output.',
 license:'LTX 2.5 の利用条件を確認してください。|Confirm acceptance of the LTX 2.5 terms.',
 refresh:'再確認してから選び直してください。|Rescan and select files again.',
 connection:'応答を待っています。接続が戻ると状態を再取得します。|Waiting for Colab. Status updates will resume after reconnection.',
 checking:'確認中|Checking',ok:'配置済み|Present',missing:'未配置|Missing',mismatch:'不一致|Mismatch',
 unreadable:'読取不可|Unreadable',authError:'承認に失敗|Approval failed',gatedError:'取得失敗|Download failed',
 sdkError:'認証環境の準備に失敗|Login setup failed',accessError:'アクセス権を確認できません|Access check failed',
 network:'取得失敗|Network error',space:'一時容量不足|Local disk full',write:'保存失敗|Write failed',
 hash:'検証失敗|Check failed',incomplete:'未完了|Incomplete',stopped:'停止しました。|Stopped.',
 failed:'取得できなかったファイルがあります。|Some files could not be downloaded.',
 done:'選択分の取得が完了しました。|Selected files are ready.',
 invalid:'選択内容を確認してください。|Check your selection.'
};
const msg=k=>t(labels[k]||k);
const size=n=>n>=1e9?(n/1e9).toFixed(2)+' GB':n>=1e6?(n/1e6).toFixed(1)+' MB':n?Math.max(1,Math.round(n/1e3))+' KB':'0 MB';
const sum=ids=>ids.reduce((total,i)=>total+files[i].bytes,0);
const selected=new Set(), entries=[],sections=[];
let state=null,pending=false,timer,started=0,lastView='',connection='';
let clockTimer,lastResponse=0;
let copyResult='';
function authHelp(){
  $('authHelp').className=copyResult==='manual'?'warn':copyResult==='copied'?'ok':'';
  $('authHelp').textContent=copyResult==='manual'?
    t('選択中のコードを Ctrl+C（Macは⌘C）でコピーしてください。|Press Ctrl+C (⌘C on Mac) to copy the selected code.'):
    copyResult==='copied'?t('コピーしました。認証ページで求められたら貼り付けてください。|Copied. Paste the code on the approval page if asked.'):
    t('求められたら上のコードを入力してください。承認後に自動で続きます。|Enter the code if asked. The download continues after approval.');
}
$('copyCode').onclick=async()=>{
  const el=$('code'),code=el.textContent;
  const active=()=>root.isConnected&&!$('auth').hidden&&el.textContent===code;
  if(!code||!active())return;
  let copied=false;
  try{
    await navigator.clipboard.writeText(code);
    copied=true;
  }catch{
    if(!active())return;
    // Some notebook frames only support copying a selection during a user gesture.
    el.focus({preventScroll:true});
    const selection=window.getSelection();
    selection.selectAllChildren(el);
    try{copied=document.execCommand('copy');}catch{}
    if(copied)selection.removeAllRanges();
  }
  if(!active())return;
  copyResult=copied?'copied':'manual';
  authHelp();
};
$('path').textContent=data.root;
function choose(ids,on){
  for(const i of ids)if(state.states[i]==='missing')on?selected.add(i):selected.delete(i);
  render();
}
const marker='<input type="checkbox" disabled><span class="placed" aria-hidden="true">✓</span>';
for(const [group,title,desc] of groups){
  const wrap=document.createElement('div');
  wrap.className='group';
  wrap.innerHTML='<div class="feature"><label class="groupName">'+marker+'<span><strong></strong><span class="required"></span><small></small></span></label>'+
    '<span class="count"></span><span class="amount"></span><button class="expand" aria-expanded="false">▾</button></div><div hidden class="files"></div>';
  $('groups').append(wrap);
  const q=selector=>wrap.querySelector(selector),box=q('input'),list=q('.files'),expand=q('.expand'),ids=[];
  box.id=group;
  expand.onclick=()=>{
    list.hidden=!list.hidden;
    expand.textContent=list.hidden?'▾':'▴';
    expand.setAttribute('aria-expanded',String(!list.hidden));
  };
  box.onchange=()=>choose(ids,box.checked);
  files.forEach((file,i)=>{
    if(file.group!==group)return;
    ids.push(i);
    const row=document.createElement('div');
    row.className='file';
    row.innerHTML='<label>'+marker+'<span></span></label><span class="fileStatus"></span><span class="amount"></span><a target="_blank" rel="noopener noreferrer">↗</a>';
    row.querySelector('label span:last-child').textContent=file.path;
    row.querySelector('.amount').textContent=size(file.bytes);
    const check=row.querySelector('input'),a=row.querySelector('a');
    a.href=file.url;check.onchange=()=>choose([i],check.checked);
    list.append(row);
    entries[i]={check,a,status:row.querySelector('.fileStatus')};
  });
  sections.push({box,ids,wrap,expand,title,desc,q,required:ids.every(i=>files[i].required)});
}
function render(){
  if(!state)return;
  const s=state,busy=s.busy,finished=s.phase==='finished',locked=pending||busy||finished,fail=Object.keys(s.errors);
  const indices=files.map((_,i)=>i),missing=indices.filter(i=>s.states[i]==='missing'),ready=indices.filter(i=>s.states[i]==='ok');
  if(busy&&s.queue.length){selected.clear();for(const i of s.queue)selected.add(i);}
  for(const i of missing)if(files[i].required)selected.add(i);
  for(const i of selected)if(!missing.includes(i))selected.delete(i);
  const chosen=[...selected],gated=chosen.some(i=>files[i].gated);
  const bad=indices.filter(i=>['unreadable','mismatch'].includes(s.states[i]));
  $('summary').textContent=msg('ok')+'  '+ready.length+' / '+files.length+(bad.length?' · '+t('要確認 |Check ')+bad.length:'');
  for(const {box,ids,expand,title,desc,q,wrap,required} of sections){
    const absent=ids.filter(i=>missing.includes(i)),checked=absent.filter(i=>selected.has(i));
    const ok=ids.filter(i=>ready.includes(i)).length,problem=ids.some(i=>s.errors[i]||bad.includes(i));
    box.hidden=ok===ids.length;
    box.disabled=locked||required||!absent.length;
    box.checked=checked.length>0&&checked.length===absent.length;
    box.indeterminate=!!checked.length&&!box.checked;
    wrap.classList.toggle('selected',checked.length>0);
    q('strong').textContent=t(title);q('small').textContent=t(desc);
    q('.required').textContent=required?t('標準|Included'):'';
    expand.setAttribute('aria-label',t(title)+t('のファイル| files'));
    const count=q('.count');
    count.textContent=(problem?t('要確認 · |Check · '):ok===ids.length?msg('ok')+' · ':'')+ok+' / '+ids.length;
    count.className='count '+(problem?'warn':ok===ids.length?'ok':'dim');
    q('.amount').textContent=absent.length?size(sum(checked.length?checked:absent)):'—';
  }
  entries.forEach(({check,status,a},i)=>{
    const st=s.states[i],issue=s.errors[i];
    check.hidden=st==='ok';
    check.disabled=locked||files[i].required||st!=='missing';check.checked=selected.has(i);
    a.title=t('配布元を開く|Open source file');a.setAttribute('aria-label',a.title+' '+files[i].path);
    status.className='fileStatus '+(issue?'error':st==='ok'?'ok':st==='missing'?'dim':'warn');
    status.textContent=msg(issue||st);
  });
  $('license').hidden=!gated||busy||finished;
  $('accepted').disabled=locked;
  $('get').disabled=locked||!chosen.length||(gated&&!$('accepted').checked);
  $('get').hidden=busy||finished;
  $('finish').hidden=finished;$('finish').disabled=locked;
  $('refresh').disabled=locked;
  $('all').disabled=locked||missing.length===chosen.length;
  $('none').disabled=locked||!chosen.some(i=>!files[i].required);
  $('stop').hidden=!busy||!s.queue.length||s.active===null;
  $('stop').disabled=pending||s.stopping;
  $('stop').textContent=s.stopping?t('停止予約済み|Stopping…'):t('このファイル後に停止|Stop after file');
  const downloading=busy&&s.queue.length>0;
  const count=chosen.length+t(chosen.length===1?' 件| file':' 件| files');
  const amount=size(sum(chosen));
  const closing=finished||s.phase==='flush';
  $('count').textContent=closing?'':downloading?count+' ·':t('選択 |Selected ')+count;
  $('total').textContent=closing?'':downloading?t('あと '+amount+'|'+amount+' remaining'):amount;
  $('total').title=downloading?t('未保存のファイルの合計です。Driveへの保存が完了するたびに減ります。|Total size of pending files. Updated after each file is saved to Drive.'):'';
  const notes=[];
  const incomplete=indices.filter(i=>files[i].required&&s.states[i]!=='ok');
  if(finished&&incomplete.length===1&&files[incomplete[0]].group==='liveaction')
    notes.push(t('保存完了。EfRLFN は使用できます。LiveActionSR を使うには CPU版10 で追加してください。|Saved and disconnected. EfRLFN is available. Use CPU 10 to add LiveActionSR.'));
  else if(finished&&incomplete.length)notes.push(t('保存完了。必須のファイルが不足しています。CPU版10で再確認し、不足分を取得してください。|Saved and disconnected. Required files are missing. Rescan in CPU 10 and download them.'));
  else if(finished||s.phase==='flushError'||s.phase==='driveError')notes.push(msg(s.phase));
  else if(!busy){
    if(ready.some(i=>files[i].group==='upscale')&&missing.some(i=>files[i].group==='liveaction')&&!fail.length){
      const only=chosen.length===1&&files[chosen[0]].group==='liveaction';
      notes.push(only?
        t('EfRLFN は配置済みです。「選択分を取得」で LiveActionSR Quality（約192 KB）だけを追加できます。LTXの再取得や認証は不要です。|EfRLFN is installed. Download selected adds only LiveActionSR Quality (~192 KB). No LTX download or sign-in is needed.'):
        t('EfRLFN は配置済みです。LiveActionSR Quality（約192 KB）を不足分に含めました。|EfRLFN is installed. Missing files include LiveActionSR Quality (~192 KB).'));
    }
    if(s.phase==='done'||s.phase==='stopped'){
      notes.push((s.phase==='stopped'?msg('stopped'):fail.length?msg('failed'):msg('done'))+' '+t('保存 |Saved ')+s.saved+' / '+s.queue.length);
      if(fail.length){
        const first=fail[0],reason=s.errors[first];
        notes.push(msg(reason)+' · '+files[first].path);
        if(reason==='accessError'||reason==='authError'||reason==='gatedError')
          notes.push(t('同じアカウントで利用条件とアクセス権を確認し、再試行してください。|Verify terms and access on the same account and retry.'));
        else notes.push(t('▾ で詳細を確認し、再取得または手動配置後に再確認してください。|Expand ▾ for details. Retry or add the files manually and rescan.'));
      }
    }
    if(bad.length)notes.push(t('既存ファイルは上書きしません。▾ で確認し、不一致のファイルを退避して再確認してください。|Existing files are preserved. Expand ▾, move mismatched files aside and rescan.')+'\n'+files[bad[0]].path);
    if(ready.length===files.length&&s.phase==='idle')notes.push(t('全ファイルが揃っています。保存を確定して終了してください。|All files are present. Select Finish and save.'));
  }
  if(connection)notes.push(msg(connection));
  $('message').hidden=!notes.length;
  $('message').className='box '+(connection||fail.length||bad.length||(finished&&incomplete.length)||s.phase.endsWith('Error')?'warn':'ok');
  $('message').textContent=notes.join('\n');
  $('auth').hidden=!s.auth?.url;
  if(s.auth?.url)$('approve').href=s.auth.url;else $('approve').removeAttribute('href');
  const code=s.auth?.url&&s.auth.code||'';
  if($('code').textContent!==code){
    $('code').textContent=code;
    copyResult='';
  }
  $('copyCode').hidden=!code;
  authHelp();
  progress();
}
function transferBar(key,done,total){
  const bar=$(key+'Bar'),pct=Math.floor((done??0)*100/total);
  bar.setAttribute('aria-valuenow',String(pct));
  bar.firstElementChild.style.width=pct+'%';
  $(key+'Bytes').textContent=done===null?t('待機中|Waiting'):size(done)+' / '+size(total);
}
function clock(){
  clearTimeout(clockTimer);
  if(!root.isConnected||!state.busy||connection==='expired')return;
  const elapsed=Math.floor((performance.now()-started)/1000);
  $('elapsed').textContent=t('経過 |Elapsed ')+Math.floor(elapsed/60)+':'+String(elapsed%60).padStart(2,'0');
  if(state.phase==='flush'){
    // Drive exposes no completion percentage. Keep elapsed time separate from kernel responses.
    const waiting=!!connection||Date.now()-lastResponse>8000;
    $('syncWait').classList.toggle('offline',waiting);
    $('lastResponse').textContent=(waiting?t('応答待ち · |Waiting · '):'')+
      t('Colab 最終応答 |Last Colab response ')+new Date(lastResponse).toTimeString().slice(0,8);
    clockTimer=setTimeout(clock,1000);
  }
}
function progress(){
  const s=state;
  $('progress').hidden=!s.busy;
  clock();
  if(!s.busy)return;
  const f=files[s.active],copying=s.phase==='copy'||s.phase==='sync';
  const retry=s.attempt>1&&s.phase==='fetch'?t(' · 再試行 | · Retry ')+(s.attempt-1):'';
  $('stage').textContent=(f?(s.queue.indexOf(s.active)+1)+' / '+s.queue.length+'  ·  ':'')+msg(s.phase)+retry;
  $('syncWait').hidden=s.phase!=='flush';
  $('transfers').hidden=!f;
  $('fileName').textContent=f?f.path:'';
  if(f){
    transferBar('fetch',copying?f.bytes:s.done,f.bytes);
    transferBar('copy',copying?s.done:null,f.bytes);
  }
}
async function request(action,args={}){
  if(pending)return;
  clearTimeout(timer);
  pending=true;
  if(action!=='state'&&state)render();
  try{
    const result=(await google.colab.kernel.invokeFunction(data.key,[action,args],{})).data['application/json'];
    connection=result.error||'';
    if(result.state){
      lastResponse=Date.now();
      if(result.state.busy&&!state?.busy)started=performance.now()-(result.state.elapsed??0)*1000;
      state=result.state;
    }
  }catch{connection='connection';}
  pending=false;
  if(!root.isConnected)return;
  const view=JSON.stringify([connection,state?.phase,state?.busy,state?.saved,state?.active,state?.stopping,state?.auth]);
  if(view!==lastView||action!=='state'||!state?.busy){lastView=view;render();}else progress();
  if(!state)$('summary').textContent=msg(connection||'connection');
  if(connection==='connection'||(state?.busy&&connection!=='expired'))timer=setTimeout(()=>request('state'),connection?3000:1100);
}
$('language').onchange=()=>{
  root.lang=$('language').value;
  root.querySelectorAll('[data-i]').forEach(el=>el.textContent=t(el.dataset.i));
  render();
};
$('all').onclick=()=>choose(files.map((_,i)=>i),true);
$('none').onclick=()=>choose([...selected],false);
$('accepted').onchange=render;
$('refresh').onclick=()=>request('refresh');
$('finish').onclick=()=>request('finish');
$('stop').onclick=()=>request('stop');
$('get').onclick=()=>request('download',{ids:[...selected],accepted:$('accepted').checked});
$('language').onchange();
void request('state');
})();
