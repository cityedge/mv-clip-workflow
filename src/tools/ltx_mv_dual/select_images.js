// The thumbnails edit the cut named on the input strip. Snapshot always
// samples the *video* being displayed, even during a sequence transition.
const imageEditor=(()=>{
  const dialog=$('imageDialog'),preview=$('imagePreview'),input=$('imageFile');
  const snap=$('snapshot'),video=$('rvVideo');
  const directory=$('shotFolder');
  for(const option of $('stillFolder').options)directory.append(option.cloneNode(true));
  let active=null,shown='';
  const blocked=()=>occupied()||!!batch||!!submitting;
  const label=role=>role==='start'?t('開始画像|Start image'):t('終了画像|End image');
  function bind(b,role){
    const changed=!!current()?.image_overrides?.[role];
    b.dataset.imageRole=role;
    b.classList.toggle('replaced',changed);
    b.disabled=blocked();
    b.title=selected+' · '+label(role)+(changed?t('（差し替え済み）| (replaced)'):'')+t('を確認・変更| · Review or replace');
    b.onclick=()=>open(role);
  }
  function missing(){
    const cut=current();
    if(!cut?.image_signature)return;
    for(const role of cut.mode==='flf2v'?['start','end']:['start']){
      const b=text('button','');
      b.append(text('span',label(role)));bind(b,role);$('images').append(b);
    }
  }
  function sync(name,hidden){
    shown=hidden?'':name;
    for(const b of all('#images button'))b.disabled=blocked();
    snap.disabled=blocked()||!shown||!folder||!current()?.project_id||video.hidden||video.seeking||video.readyState<2||!video.videoWidth;
    snap.title=blocked()?t('処理の完了を待ってください|Wait for processing to finish'):
      snap.disabled?t('動画の読み込み後に使えます|Load a video first'):
      t('表示中のフレームを作品にPNGで保存|Save the displayed frame as a PNG in this project');
  }
  async function upload(file,send,progress){
    let id;
    const transfer=LTX25Upload.create((action,args)=>{
      if(action==='upload_begin')id=args.id;
      return call(action,args);
    },s=>{if(s.phase==='uploading')progress(Math.round(100*s.sent/s.total)+'%');},{timeoutMs:90000});
    try{
      await transfer.upload(file,'image');
      return await send(id);
    }finally{if(id)await call('upload_abort',{id}).catch(()=>{});}
  }
  const portraitInput=$('portraitFile');
  let portraitRequest;
  function pickPortrait(picker){
    portraitRequest={picker,cut:selected,project:{folder,project_id:current()?.project_id}};
    portraitInput.value='';
    portraitInput.click();
  }
  async function selectPortrait(picker,added){
    refreshPortraits(added.files);
    picker.value=added.name;
    picker.dispatchEvent(new Event('change'));
    if(picker.id==='refFile')await saveDraft();
  }
  portraitInput.onchange=()=>{
    const file=portraitInput.files?.[0],request=portraitRequest;
    portraitRequest=null;
    portraitInput.value='';
    if(!file||!request||blocked())return;
    const {project,cut,picker}=request;
    const generation=picker.id==='refFile';
    void exclusive(async()=>{
      if(!project?.project_id||folder!==project.folder||current()?.project_id!==project.project_id)
        throw Error(t('作品を選び直してください|Reselect the project'));
      if(selected!==cut||(generation&&!hasScene()))
        throw Error(t('カットを選び直してください|Select the cut again'));
      if(!file.size||file.size>20*1024*1024||!/\.(png|jpe?g|webp)$/i.test(file.name))
        throw Error(t('PNG・JPEG・WebPを20 MB以内で選んでください|Choose a PNG, JPEG or WebP up to 20 MB'));
      notice(t('参照画像を追加中…|Adding portrait…'));
      const added=await upload(file,id=>call('mv_image_portrait',{...project,upload:id}),
        p=>notice(t('転送中 |Uploading ')+p));
      await selectPortrait(picker,added);
      notice(t('参照画像を追加しました · |Added portrait · ')+added.name);
    });
  };
  snap.onclick=()=>{if(!snap.disabled&&!blocked())void exclusive(capture);};
  async function capture(){
    if(video.seeking||video.readyState<2||!shown)throw Error(t('映像を読み込んでください|Load a video first'));
    const frame=document.createElement('canvas');
    frame.width=video.videoWidth;frame.height=video.videoHeight;
    const tag=shown.split('/').pop().match(/^([a-z0-9_-]{1,80}?_T\d+)_/i)?.[1]||'video';
    const stamp={folder,project_id:current().project_id,tag,ms:Math.round(video.currentTime*1000)};
    // No await before drawImage. Loading and PNG encoding cannot move the capture time.
    frame.getContext('2d').drawImage(video,0,0);
    const progress=p=>notice(t('スナップショットを保存中 |Saving snapshot ')+p);
    progress('');
    const png=await new Promise(resolve=>frame.toBlob(resolve,'image/png'));
    if(!png)throw Error(t('フレームを取得できません|Could not capture this frame'));
    const savedFrame=await upload(new File([png],'snapshot.png',{type:'image/png'}),
      id=>call('mv_image_snapshot',{...stamp,upload:id}),progress);
    notice(t('スナップショット保存済み · |Snapshot saved · ')+tag+' · '+(stamp.ms/1000).toFixed(3)+'s');
    return savedFrame;
  }
  function hint(message,error=false){
    $('imageHint').textContent=message;
    $('imageHint').classList.toggle('error',error);
  }
  function buttons(s){
    const busy=s.saving||s.loading;
    directory.disabled=busy;
    $('imageClose').disabled=s.saving;
    $('imageBrowse').disabled=busy;
    $('imageRestore').disabled=busy||!!s.picker||!s.original||!s.req.expected[s.req.role];
    $('imageApply').disabled=busy||!s.pick;
    $('shotPrev').disabled=busy||!s.offset;
    $('shotNext').disabled=busy||s.offset+s.page>=s.total;
    for(const b of all('#shotGrid button')){
      b.disabled=busy||!b.querySelector('img').getAttribute('src');
      b.setAttribute('aria-pressed',String(s.pick?.directory===directory.value&&s.pick.name===b.dataset.name));
    }
  }
  function choose(s,pick,src,caption){
    if(s.url)URL.revokeObjectURL(s.url);
    s.url=pick?.file?src:'';
    s.pick=pick;
    if(src)preview.src=src;else preview.removeAttribute('src');
    $('imageLabel').textContent=caption;
    if(s.picker)hint(pick&&pick.directory!=='references'?
      t('人物参照用に references に保存します。同じ画像は再利用します。|Save to references, reusing identical files.'):
      t('顔がはっきり写っている画像を選んでください。|Choose an image with a clear face.'));
    else hint(pick?t('このカットだけに適用します|Applies only to this cut'):t('元画像と作成済みの動画は保持されます|Original images and renders are kept'));
    buttons(s);
  }
  async function gallery(s,offset,initial=false){
    const source=directory.value;
    const grid=$('shotGrid');
    grid.replaceChildren();$('shotCount').textContent='…';
    s.loading=true;buttons(s);
    try{
      const data=await call('mv_image_gallery',{...s.req,directory:source,offset,initial});
      if(s!==active)return;
      Object.assign(s,{offset:data.offset,total:data.total,page:data.page});
      if(initial&&s.picker){
        choose(s,null,data.current,s.req.current||t('参照画像なし|No reference'));
      }else if(initial){
        s.original=data.original;
        const changed=!!s.req.expected[s.req.role];
        choose(s,null,changed?data.current:s.original,changed?t('使用中 · 差し替え済み|Current · Replaced'):t('使用中 · 元画像|Current · Original'));
      }
      $('shotCount').textContent=data.total?(data.offset+1)+'–'+(data.offset+data.items.length)+' / '+data.total:'';
      if(!data.total)grid.append(text('small',source==='snapshots'?
        t('動画の下の「スナップショット」でフレームを保存できます。|Click Snapshot below the video to save a frame.'):
        t('画像がありません。|No images.')));
      for(const shot of data.items){
        const b=text('button',''),pic=document.createElement('img');
        if(shot.src)pic.src=shot.src;
        pic.alt='';b.title=b.dataset.name=shot.name;
        b.append(pic,text('small',shot.label));grid.append(b);
        b.onclick=()=>choose(s,{kind:'project',directory:source,name:shot.name},shot.src,source+' / '+shot.label);
      }
    }catch(e){if(s===active){$('shotCount').textContent='';hint(e.message,true);}}
    finally{if(s===active){s.loading=false;buttons(s);}}
  }
  function open(role,picker=null){
    const c=current();
    if(blocked()||!c||dialog.open)return;
    viewer.pause();pauseAudition();
    const req={folder,project_id:c.project_id,cut:selected,role,fingerprint:c.image_signature,expected:c.image_overrides||{}};
    if(picker)req.current=picker.value;
    const s=active={req,picker,pick:null,saving:false,loading:true,offset:0,page:0,total:0};
    directory.value='snapshots';
    $('imageRestore').hidden=$('imageBrowse').hidden=$('imageFormats').hidden=!!picker;
    $('imageTitle').textContent=selected+' · '+(picker?role==='reference'?
      t('人物参照|Person reference'):t('顔補修 · 本人参照|Face repair · Identity'):label(role));
    $('imageLabel').textContent=$('shotCount').textContent='';
    preview.removeAttribute('src');$('shotGrid').replaceChildren();
    hint(t('画像を読み込み中…|Loading images…'));
    dialog.showModal();
    void gallery(s,0,true);
  }
  directory.onchange=()=>{
    const s=active;
    if(!s||s.loading||s.saving)return;
    choose(s,null,'',t('画像を選択してください|Select an image'));
    void gallery(s,0);
  };
  $('imageBrowse').onclick=()=>{input.value='';input.click();};
  preview.onerror=()=>{
    if(active?.pick?.file&&preview.src===active.url){
      active.pick=null;buttons(active);
      hint(t('画像を読み込めません。別のファイルを選んでください|Cannot open this image. Choose another file.'),true);
    }
  };
  input.onchange=()=>{
    const file=input.files?.[0],s=active;
    if(!s||!file||s.saving)return;
    if(!file.size||file.size>20*1024*1024||!/\.(png|jpe?g|webp|bmp)$/i.test(file.name)){
      s.pick=null;buttons(s);
      hint(t('対応形式の画像を20 MB以内で選んでください|Choose a supported image up to 20 MB'),true);return;
    }
    choose(s,{kind:'pc',file},URL.createObjectURL(file),file.name);
  };
  $('shotPrev').onclick=()=>gallery(active,active.offset-active.page);
  $('shotNext').onclick=()=>gallery(active,active.offset+active.page);
  $('imageClose').onclick=()=>dialog.close();
  dialog.oncancel=e=>{if(active?.saving)e.preventDefault();};
  dialog.onclose=()=>{
    if(active?.url)URL.revokeObjectURL(active.url);
    active=null;input.value='';preview.removeAttribute('src');$('shotGrid').replaceChildren();
  };
  function apply(pick){
    const s=active;
    if(!s||!pick||s.saving||blocked())return;
    const {req}=s;
    void exclusive(async()=>{
      s.saving=true;buttons(s);
      try{
        hint(t('保存中…|Saving…'));
        if(folder!==req.folder||selected!==req.cut||current()?.project_id!==req.project_id)
          throw Error(t('カットを選び直してください|Select the cut again'));
        if(s.picker){
          const added=await call('mv_image_portrait',{...req,...pick});
          await selectPortrait(s.picker,added);
          dialog.close();
          notice(t('参照画像を選択しました · |Selected portrait · ')+added.name);
          return;
        }
        await saveDraft();
        const send=id=>call('mv_image_set',{...req,kind:pick.kind,upload:id,name:pick.name,directory:pick.directory});
        if(pick.file)await upload(pick.file,send,p=>hint(t('転送中 |Uploading ')+p));
        else await send();
      }catch(e){
        s.saving=false;buttons(s);hint(e.message,true);return;
      }
      dialog.close();
      await listCuts();
      await selectCut(req.cut);
      await viewer.refresh(false);
      notice(req.cut+' · '+label(req.role)+(pick.kind==='original'?t('を元に戻しました| restored'):t('を変更しました| replaced')));
    });
  }
  $('imageRestore').onclick=()=>apply({kind:'original'});
  $('imageApply').onclick=()=>apply(active?.pick);
  const openPortrait=picker=>open(picker.id==='refFile'?'reference':'repair',picker);
  return {bind,missing,sync,pickPortrait,openPortrait,capture};
})();
