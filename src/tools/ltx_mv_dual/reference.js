Object.assign(text.ja, {
  refTitle:'人物参照',refEnable:'このカットで使用',refFile:'参照画像',refFirst:'MSR 第1パス',refSecond:'MSR 第2パス',
  refLoRA:'LoRA 強度',refGuide:'参照強度',refOff:'オフ',refChoose:'画像を選択',refMissing:'画像がありません',
  refNote:'作品の references に正面の顔写真を1枚ずつ置き、上段の「一覧を更新」を押してください。PNG・JPEG・WebPに対応。',
  ref25:'本人を pic1 として動画プロンプトに指定できます。記載がなければ生成時に補います。',
  ref23:'最も大きな顔を中心に切り出します。参照強度1でも有効です。強度を上げると計算量が増えます。',
});
Object.assign(text.en, {
  refTitle:'Person reference',refEnable:'Use for this cut',refFile:'Reference image',refFirst:'MSR · Pass 1',refSecond:'MSR · Pass 2',
  refLoRA:'LoRA strength',refGuide:'Reference strength',refOff:'Off',refChoose:'Choose an image',refMissing:'Missing image',
  refNote:'Place front portraits (PNG, JPEG or WebP) in the project’s references folder and refresh the project list.',
  ref25:'Refer to the person as pic1 in the prompt. If omitted, this will be added at generation time.',
  ref23:'Crops around the largest face. Guidance 1 is active. Higher guidance requires more computation.',
});
let referenceFolder='', referenceFiles=[];
const refKeys = {msr1:'refM1',msr2:'refM2',lora:'refL',guidance:'refG'};
function referenceValues(){
  const result={enabled:$('refEnabled').checked,name:$('refFile').value};
  for(const [key,id] of Object.entries(refKeys))result[key]=$(id).valueAsNumber;
  return result;
}
function applyReference(v){
  const ref=v.reference||{};
  referenceFiles=v.reference_files||[];
  $('refEnabled').checked=!!ref.enabled;
  const list=$('refFile');
  list.replaceChildren(new Option('', ''));
  for(const file of referenceFiles)list.add(new Option(file,file));
  if(ref.name&&!referenceFiles.includes(ref.name))list.add(new Option('',ref.name));
  list.value=ref.name||'';
  for(const [key,id] of Object.entries(refKeys))$(id).value=ref[key]??$(id).defaultValue;
  showReference();
}
function listReferences(folder,info){
  const ref=folder&&folder===referenceFolder?referenceValues():null;
  referenceFolder=folder;
  applyReference({reference:ref,reference_files:info?.reference_files});
}
function showReference(){
  const ref=referenceValues(), list=$('refFile'), status=$('refStatus');
  const msr=($('engineChoice').value==='inherit'?projectEngine:$('engineChoice').value)==='LTX25';
  const full=($('methodChoice').value==='inherit'?projectMethod:$('methodChoice').value)==='full8';
  const missing=ref.enabled&&!referenceFiles.includes(ref.name);
  if(list.options.length)list.options[0].textContent=mt('refChoose');
  if(ref.name&&!referenceFiles.includes(ref.name))list.selectedOptions[0].textContent=mt('refMissing')+' · '+ref.name;
  status.classList.toggle('missing',missing);
  status.textContent=(msr?'MSR V2':'Best Face ID')+' · '+(!ref.enabled?mt('refOff'):missing?mt('refMissing'):ref.name);
  $('refMSR').hidden=!msr;
  $('refMSR2').hidden=!msr||full;
  $('refLoRA').hidden=$('refGuide').hidden=msr;
  $('refHint').textContent=mt(msr?'ref25':'ref23');
}
$('personRef').addEventListener('change', e=>{
  if(e.target.id==='refFile')$('refEnabled').checked=!!e.target.value;
  if(e.target.type==='number'&&!e.target.validity.valid)e.target.value=e.target.defaultValue;
  if(e.target.type==='number'&&!e.target.value)e.target.value=e.target.defaultValue;
  showReference();
  if(mvContext)void mvRun(mvDraft);
});
for(const id of ['engineChoice','methodChoice'])$(id).addEventListener('change',showReference);
