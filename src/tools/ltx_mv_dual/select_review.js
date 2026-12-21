// Only load the displayed take's record on demand. Keep an open dialog pinned to that take.
const review=$('reviewDialog'),reviewBody=$('reviewBody');
let inspectedTake=null,reviewSeq=0;
function showTakeSeed(clip){
  inspectedTake=clip?.take?clip:null;
  $('takeSettings').disabled=!inspectedTake;
  $('rvFile').title=$('rvFile').textContent;
  if(!review.open)renderTakeSeed(inspectedTake);
}
$('closeReview').onclick=()=>review.close();
review.onclose=()=>{
  reviewSeq++;
  reviewBody.replaceChildren();
  renderTakeSeed(inspectedTake);
};
function reviewPrompt(title,value){
  const line=text('div','','line'),body=text('p',value||t('記録なし|Not recorded'),'promptRecord');
  line.append(text('b',title));
  if(value){
    const copy=text('button',t('コピー|Copy'));
    copy.onclick=async()=>{
      try{await navigator.clipboard.writeText(value);copy.textContent=t('コピー済|Copied');}
      catch{
        const range=document.createRange(),selection=window.getSelection();
        range.selectNodeContents(body);selection.removeAllRanges();selection.addRange(range);
        copy.textContent=/Mac/.test(navigator.platform)?'⌘C':'Ctrl+C';
      }
    };
    line.append(copy);
  }
  reviewBody.append(line,body);
}
function drawReview(d){
  reviewBody.replaceChildren();
  const missing=t('記録なし|Not recorded'),off=t('なし|None');
  const grid=text('dl','','reviewGrid'),opt=d.options||{},ref=d.reference;
  function row(label,value){
    grid.append(text('dt',t(label)),text('dd',String(value??missing)));
  }
  const dims=d.repair?opt:d;
  row('エンジン|Engine',['LTX23','LTX25'].includes(d.model)?engine(d.model):null);
  row('解像度|Resolution',dims.width&&dims.height?dims.width+' × '+dims.height:null);
  if(d.repair){
    row('補修元|Source take',opt.source);
    row('描き直し|Redraw',d.redraw);
    row('描き直し強度|Denoise',opt.denoise);
    row('LTX反映度|LTX strength',opt.strength);
    row('間隔（フレーム）|Interval (frames)',opt.interval);
    row('代表画像数|Anchors',d.anchors);
    row('検出信頼度|Detection threshold',opt.confidence);
    row('顔周囲の余白|Crop padding',opt.padding);
  }else{
    row('生成方式|Method',['8plus3','full8'].includes(d.method)?method(d.method):null);
    row('生成モード|Mode',d.mode?.toUpperCase());
    row(ref?.technique==='MSR V2'&&Object.hasOwn(ref,'msr_pre')?'MSR 前フレーム|MSR pre-frames':'前フレーム|Pre-frames',d.pre_frames);
    row('後フレーム|Post-frames',d.post_frames);
    row('音源区間（秒）|Audio range (s)',d.audio_mode==='none'?off:
      d.start!=null&&d.end!=null?Number(d.start).toFixed(3)+' – '+Number(d.end).toFixed(3):null);
    row('歌唱ガイド|Vocal guide',({mix:t('原曲|Mix'),vocals:t('分離ボーカル|Vocals'),unguided:t('音源参照なし|No audio guide'),none:off})[d.voice]);
    row('長さ（秒）|Duration (s)',d.seconds==null?null:Number(d.seconds).toFixed(3));
    row('画像の配置|Fit',({crop:t('切り抜き|Crop'),contain:t('全体を収める|Contain')})[d.fit]);
    row('人物参照|Person reference',ref?.technique??(d.project_id?off:null));
    if(ref?.technique==='MSR V2'){
      row('MSR · Pass 1',ref.msr1);
      if(d.method!=='full8')row('MSR · Pass 2',ref.msr2);
    }else if(ref?.technique==='Best Face ID'){
      row('LoRA 強度|LoRA strength',ref.lora);
      row('参照強度|Guidance',ref.guidance);
    }
  }
  reviewBody.append(grid);
  const images=text('div','','reviewImages');
  function picture(label,name,src){
    const figure=text('figure','');
    figure.append(text('figcaption',t(label)));
    if(typeof src==='string'&&src.startsWith('data:image/jpeg;base64,')){
      const img=document.createElement('img');
      img.alt=t(label);img.src=src;figure.append(img);
    }
    figure.append(text('small',name||missing));images.append(figure);
  }
  if(!d.repair){
    picture('開始画像|Start image',d.images?.start,d.previews?.start);
    if(d.mode==='flf2v'||d.images?.end)picture('終了画像|End image',d.images?.end,d.previews?.end);
  }
  if(opt.portrait||ref?.name)picture('人物参照|Portrait',opt.portrait||ref.name,opt.thumbnail||d.previews?.reference);
  if(images.childElementCount)reviewBody.append(images);
  if(!d.repair&&!d.previews)reviewBody.append(text('small',t('このテイクには当時の縮小画像の記録がありません。|No historical thumbnails for this take.')));
  reviewPrompt(d.repair?t('描き直し指示|Redraw instruction'):t('動画プロンプト|Video prompt'),dims.prompt);
  if(dims.effective_prompt&&dims.effective_prompt!==dims.prompt)
    reviewPrompt(t('モデルに渡したプロンプト|Effective prompt'),dims.effective_prompt);
}
$('takeSettings').onclick=async()=>{
  const clip=inspectedTake;
  if(!clip)return;
  const id=groups.find(g=>g.takes.some(f=>f.token===clip.token))?.id;
  if(!id)return;
  const seq=++reviewSeq,request={folder,cut:id,token:clip.token,revision:clip.revision};
  pause();
  $('reviewTitle').textContent=id+' · '+takeId(clip)+'　'+t('生成時の設定|Take settings');
  $('reviewName').textContent=clip.name;
  renderTakeSeed(clip);
  reviewBody.textContent=t('記録を読み込み中…|Loading record…');
  review.showModal();review.scrollTop=0;
  try{
    const d=await call('mv_take_settings',request);
    if(seq!==reviewSeq||!review.open)return;
    renderTakeSeed(d.repair?{...clip,repair_seed:d.seed,source_seed:d.source_seed??clip.source_seed}:
      {...clip,seed:d.seed??clip.seed});
    drawReview(d);
  }catch(e){
    if(seq===reviewSeq&&review.open)reviewBody.textContent=e.message;
  }
};
