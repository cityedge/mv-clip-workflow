let projectEngine = 'LTX25';
function engineValues(v) {
  v.engine = $('engineChoice').value;
  v.engine_default = projectEngine;
  v.engine_folder = $('mvProject').value;
}
function showEngine(state=lastState) {
  const en = language === 'en';
  const label = tag => tag === 'LTX23' ? 'LTX 2.3' : 'LTX 2.5';
  const choice = $('engineChoice');
  $('engineDefault').value = projectEngine;
  $('engineDefault').disabled = !$('mvProject').value || $('mvProject').disabled;
  choice.options[0].textContent = (en?'Use default · ':'標準に従う · ')+label(projectEngine);
  const next = choice.value==='inherit' ? projectEngine : choice.value;
  const active = state?.busy && state.operation==='generate' && state.target_engine;
  $('engineStatus').textContent = (active ? (en?'Generating · ':'生成中 · ') : (en?'Next · ':'次の生成 · '))+
    label(active||next)+(state?.last_engine ? (en?' / Last · ':' / 前回 · ')+label(state.last_engine) : '');
}
function applyEngine(v) {
  projectEngine=v.engine_default;
  $('engineChoice').value=v.engine;
}
$('engineDefault').onchange=()=>{
  const engine=$('engineDefault').value;
  void mvRun(async()=>{
    try { projectEngine=await call('engine_default',{folder:$('mvProject').value,engine}); }
    finally { showEngine(); }
  });
};
$('engineChoice').onchange=()=>{
  showEngine();
  if(mvContext)void mvRun(mvDraft);
};
