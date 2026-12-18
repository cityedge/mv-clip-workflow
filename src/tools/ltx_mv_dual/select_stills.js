// Read-only browsing has its own cursor. Never call selectCut or write a draft here.
const stillBrowser=(()=>{
  const dir=$('stillFolder'),grid=$('stillGrid'),dialog=$('stillDialog');
  let projectKey='',pageToken=0,imageToken=0,page=null,index=0,large=null,message='',failure='',incomplete=false;
  const request=()=>({folder,project_id:cuts[0]?.project_id,directory:dir.value});
  const buttonAt=i=>grid.children[i];
  function label(){
    const position=page?page.offset+index:0,total=page?.total||0;
    $('stillBack').disabled=!page||!page.offset;
    $('stillNext').disabled=!page||page.offset+page.limit>=total;
    $('stillPrevImage').disabled=$('stillZoomPrev').disabled=!position;
    $('stillNextImage').disabled=$('stillZoomNext').disabled=position+1>=total;
    $('stillPosition').textContent=total?(position+1)+' / '+total:'';
    $('stillPage').textContent=total?(page.offset/page.limit+1)+' / '+Math.ceil(total/page.limit):'—';
    $('stillCount').textContent=incomplete?t('一部未取得 · 更新してください|Incomplete · Refresh to retry'):total?total+t(' 枚 · | images · ')+
      (['images','references'].includes(dir.value)?t('ファイル名順|By name'):t('新しい順|Newest first')):failure||t(message);
    $('stillMessage').textContent=$('stillZoomMessage').textContent=failure||t(message);
    $('stillZoom').disabled=!large?.src;
    $('stillName').textContent=$('stillName').title=$('stillCaption').textContent=page?.names[index]||'';
    $('stillInfo').textContent=large?.src?large.width+' × '+large.height+' px · '+
      (large.bytes>=1048576?(large.bytes/1048576).toFixed(2)+' MiB':Math.ceil(large.bytes/1024)+' KiB'):'';
  }
  function picture(src){
    for(const img of [$('stillPhoto'),$('stillLarge')]){
      img.hidden=!src;
      if(src)img.src=src;
      else img.removeAttribute('src');
    }
  }
  async function choose(i){
    const token=++imageToken;
    index=i;large=null;failure='';message='読み込み中…|Loading…';
    for(const b of grid.children)b.setAttribute('aria-pressed',String(b===buttonAt(i)));
    picture(buttonAt(i).querySelector('img')?.src);
    label();
    try{
      // Skip intermediate selections when holding down an arrow key.
      if(buttonAt(i).querySelector('img'))await new Promise(resolve=>setTimeout(resolve,100));
      if(token!==imageToken)return;
      const [item]=await call('mv_stills',{...request(),names:[page.names[i]],large:true});
      if(token!==imageToken)return;
      large=item;
      message=item.src?'':'表示できません。画像を確認してください。|Cannot display this image. Check the file.';
      picture(item.src);
    }catch(e){
      if(token!==imageToken)return;
      failure=e.message;
    }
    label();
  }
  async function load(number,at=0){
    const token=++pageToken;
    ++imageToken;
    page=large=null;index=0;failure='';incomplete=false;
    grid.replaceChildren();picture('');
    const args=request();
    message=args.project_id?'読み込み中…|Loading…':'作品を選択してください。|Select a project.';
    label();
    if(!args.project_id)return;
    try{
      const result=await call('mv_stills',{...args,page:number});
      if(token!==pageToken)return;
      page=result;
      if(!page.total){
        message='画像がありません。|No images.';
        dialog.close();label();return;
      }
      page.names.forEach((name,i)=>{
        const b=document.createElement('button'),caption=document.createElement('span');
        b.title=caption.textContent=name;
        b.append(caption);
        b.onclick=()=>{
          if(i!==index||!large?.src)void choose(i);
          if(!$('stillPane').getClientRects().length)$('mobilePreview').click();
        };
        grid.append(b);
      });
      void choose(at<0?page.names.length-1:Math.min(at,page.names.length-1));
      // Keep each Drive read small and yield between groups, especially during a job.
      for(let i=0;i<result.names.length;){
        const names=result.names.slice(i,i+(state.busy||batch?1:3));
        const items=await call('mv_stills',{...args,names});
        if(token!==pageToken)return;
        for(const item of items){
          const b=buttonAt(i++);
          if(item.src){
            const img=new Image();img.alt='';img.src=item.src;b.prepend(img);
          }else b.prepend('⚠');
        }
      }
    }catch(e){
      if(token!==pageToken)return;
      if(!page){failure=e.message;dialog.close();label();}
      else{incomplete=true;label();}
    }
  }
  function step(delta){
    if(!page||!page.total)return;
    const i=index+delta,position=page.offset+i;
    if(position<0||position>=page.total)return;
    if(i<0||i>=page.names.length)void load(page.offset/page.limit+delta,delta<0?-1:0);
    else void choose(i);
  }
  dir.onchange=()=>load(0);
  $('stillRefresh').onclick=()=>load(page?page.offset/page.limit:0,index);
  $('stillBack').onclick=()=>load(page.offset/page.limit-1);
  $('stillNext').onclick=()=>load(page.offset/page.limit+1);
  $('stillPrevImage').onclick=$('stillZoomPrev').onclick=()=>step(-1);
  $('stillNextImage').onclick=$('stillZoomNext').onclick=()=>step(1);
  $('stillZoom').onclick=()=>dialog.showModal();
  $('stillClose').onclick=()=>dialog.close();
  document.addEventListener('keydown',e=>{
    if(!root.isConnected||(!root.contains(e.target)&&e.target!==document.body))return;
    if(!projectKey||e.target.matches('input,select,textarea')||e.altKey||e.ctrlKey||e.metaKey)return;
    if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
      e.preventDefault();step(e.key==='ArrowLeft'?-1:1);
    }
  });
  function sync(){
    const active=tab==='stills'&&!session&&!finished;
    $('stillPane').hidden=!active;
    const key=active?JSON.stringify([folder,cuts[0]?.project_id]):'';
    if(key===projectKey){if(active)label();return;}
    projectKey=key;
    if(active)void load(0);
    else{
      ++pageToken;++imageToken;
      dialog.close();grid.replaceChildren();picture('');page=large=null;
    }
  }
  return {sync};
})();
