// Persist the new choice before reloading image slots or the batch summary.
async function switchInputs(event){
  if(!hasScene()||occupied())return;
  const owner=scene, c=current(), mode=$('cutMode').value, guide=$('voiceChoice').value;
  // Unguided takes still use song timing, audition and the original mix.
  const sound=guide!=='none', wasSound=scene.audio_mode==='file';
  if(mode===scene.mode&&sound===wasSound){edited(event);return;}
  await exclusive(async()=>{
    const bad=invalidField();
    if(bad){
      $('cutMode').value=owner.mode;
      $('voiceChoice').value=wasSound?owner.voice:'none';
      throw Error(selected+' · '+fieldLabel(bad));
    }
    releaseAudio();
    if(!sound&&wasSound)$('seconds').value=String(Math.min(30,Number((+$('end').value-+$('start').value).toFixed(6))));
    if(sound&&!wasSound&&!owner.song_range&&!c.start)
      $('end').value=String(+$('start').value + +$('seconds').value);
    owner.mode=mode;owner.audio_mode=sound?'file':'none';
    $('silent').hidden=sound;$('sound').hidden=!sound;
    revision++;
    await saveDraft();
    await listCuts();
    await selectCut(c.id);
    if(sound!==wasSound){
      details=detailTabs.one=true;
      notice(sound?t('音源の開始・終了秒を確認してください。|Check the audio range.'):
        t('音源なしで生成します。長さを確認してください。|Silent output. Check the duration.'));
    }
  });
}
$('voiceChoice').onchange=$('cutMode').onchange=switchInputs;

(()=>{
  const dialog=$('cutDialog'),type=$('extraType'),source=$('extraSource'),take=$('extraTake');
  const apply=$('extraApply'),hint=$('extraStatus');
  let removing=false,owner,busy=false;
  function sync(){
    const isTake=type.value==='take',copy=isTake||type.value==='copy';
    $('extraFrom').hidden=$('extraGroups').hidden=!copy;
    $('extraVideo').hidden=!isTake;
    let message='';
    if(isTake){
      const files=viewer.files(source.value).filter(f=>f.take&&!/_T\d+_LTX2[35]_(F8_)?FIX_/i.test(f.name));
      const active=source.value===$('rvCut').value?$('rvTake').value:'';
      options(take,files.map(f=>[f.name,f.name]),active);
      if(!files.length)message=t('生成テイクがありません。|No generation takes.');
    }else if(copy&&!cuts.find(c=>c.id===source.value)?.editable)
      message=t('コピー元の素材を確認してください。|Check the source media.');
    hint.textContent=message;
    apply.disabled=busy||!!message;
  }
  function open(remove){
    if(occupied()||batch||!current())return;
    viewer.pause();pauseAudition();
    removing=remove;
    const c=current();
    owner={folder,project_id:c.project_id};
    $('extraTitle').textContent=remove?t('追加カットを削除|Remove extra cut'):t('カット追加|Add cut');
    $('extraForm').hidden=remove;
    $('extraWarning').hidden=!remove;
    apply.classList.toggle('remove',remove);
    apply.textContent=remove?t('リストから削除|Remove from list'):t('作成|Create');
    if(remove){
      Object.assign(owner,{cut:c.id,fingerprint:c.image_signature});
      $('extraWarning').textContent=c.id+' · '+c.label+' — '+t('追加カットをリストから削除します。元に戻せません。生成済み動画・画像・アップスケール済み動画は残ります。|Remove this extra cut permanently from the list? Images, renders and upscales are kept.');
      hint.textContent='';apply.disabled=false;
    }else{
      $('extraLabel').value='';
      options(source,cuts.map(row=>[row.id,row.id+' · '+(row.label||row.section||'')]),selected);
      type.querySelector('[value="frame"]').disabled=$('snapshot').disabled;
      type.value=hasScene()?'copy':'blank';
      for(const el of all('#extraGroups input'))el.checked=el.value!=='seed';
      sync();
    }
    dialog.showModal();
  }
  type.onchange=source.onchange=sync;
  $('addCut').onclick=()=>open(false);
  $('removeCut').onclick=()=>open(true);
  dialog.oncancel=e=>{if(busy)e.preventDefault();};
  $('extraClose').onclick=()=>dialog.close();
  apply.onclick=()=>exclusive(async()=>{
    busy=true;
    const fields=dialog.querySelectorAll('button, input, select');
    for(const el of fields)el.disabled=true;
    hint.textContent=t('保存中…|Saving…');
    try{
      const req={...owner};
      const adjacent=cuts[Math.max(0,cuts.indexOf(current())-1)]?.id;
      if(removing){clearTimeout(saveTimer);await writing;}
      else{
        await saveDraft();
        req.label=$('extraLabel').value;
        if(type.value==='frame'){
          req.frame=(await imageEditor.capture()).path;
        }else if(type.value!=='blank'){
          req.cut=source.value;
          req.groups=all('#extraGroups input:checked').map(el=>el.value);
          if(type.value==='take'){
            const f=viewer.files(req.cut).find(x=>x.name===take.value);
            if(!f)throw Error(t('動画一覧を更新してください|Refresh videos'));
            Object.assign(req,{token:f.token,revision:f.revision});
          }
        }
      }
      const result=await call(removing?'mv_extra_remove':'mv_extra_create',req);
      dialog.close();
      fillScene(null);viewer.clear();queueStart='';batchSummary=null;
      if(removing&&pending)pending=pending.filter(id=>id!==result.id);
      if(!pending?.length)pending=null;
      await listCuts();
      await openListedCut(removing?adjacent:result.id,'one');
      await viewer.refresh(false);
      notice(result.id+(removing?t(' を削除しました。動画は保持しています。| removed. Files retained.'):t(' を作成しました。| created.')));
    }catch(e){
      if(!dialog.open)throw e;
      hint.textContent=e.message;
    }finally{
      busy=false;for(const el of fields)el.disabled=false;
    }
  });
})();
