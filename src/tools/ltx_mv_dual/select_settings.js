const policy=(()=>{
  let saved=session11.settings.current, warning=session11.settings.warning;
  const defaults=session11.settings.defaults, section=$('advanced');
  const button=root.querySelector('[data-tab="advanced"]');
  $('runtimeRestart').hidden=!session11.manualRestart;
  $('postFreeRow').hidden=!session11.managedBackend;
  options($('msrPreDefault'),Array.from({length:25},(_,i)=>[String(i),i+'F']),String(saved.msr_pre));
  if(session11.managedBackend)section.querySelector('.policyNote').dataset.t=
    '推論中のComfyUI停止、GPUメモリ不足、CPUとGPUの配置不一致では、再起動して同じSeedで1回だけ再試行します。|If ComfyUI exits during inference or reports a CUDA memory or CPU/GPU device error, restart and retry once with the same seed.';
  const read=()=>({flf_restart:$('flfRestart').value==='yes',guide_reserve:$('guideReserve').value,
    free_after_generate:$('freeAfterGenerate').value==='yes',
    msr_pre:Number($('msrPreDefault').value),
    history_timeout:$('historyTimeout').valueAsNumber,history_retries:$('historyRetries').valueAsNumber,
    restart_after:$('restartAfter').valueAsNumber,mp3_pcm:$('mp3Pcm').value==='yes'});
  const dirty=()=>{
    const draft=read();
    return Object.keys(defaults).some(k=>draft[k]!==saved[k]);
  };
  function fill(data){
    $('msrPreDefault').value=String(data.msr_pre);
    $('freeAfterGenerate').value=data.free_after_generate?'yes':'no';
    $('flfRestart').value=data.flf_restart?'yes':'no';
    $('guideReserve').value=data.guide_reserve;
    $('restartAfter').value=data.restart_after;
    $('historyTimeout').value=data.history_timeout;
    $('historyRetries').value=data.history_retries;
    $('mp3Pcm').value=data.mp3_pcm?'yes':'no';
  }
  function sync(){
    const changed=dirty(),busy=occupied()||!!batch;
    const invalid=['restartAfter','historyTimeout','historyRetries'].find(id=>!validNumber($(id)));
    button.classList.toggle('warn',changed||warning);
    $('policyStatus').textContent=invalid?t('整数を指定 |Enter a whole number ')+$(invalid).min+'–'+$(invalid).max:
      changed?t('未適用|Not applied'):warning?t('初期値を使用|Using defaults'):t('適用中|Active');
    $('policyStatus').classList.toggle('warn',changed||warning);
    $('policyWarning').hidden=!warning;
    for(const el of section.querySelectorAll('select,input,button'))el.disabled=busy;
    $('policyRestart').disabled=busy||state.restart_allowed===false;
    $('policySave').disabled=busy||!!invalid||(!changed&&!warning);
  }
  section.oninput=section.onchange=sync;
  $('policyDefault').onclick=()=>{fill(defaults);sync();};
  $('policySave').onclick=()=>exclusive(async()=>{
    const info=await call('runtime_options',{save:read()});
    saved=info.current;warning=info.warning;fill(saved);
    setChoices();refreshPaddingIssues();
    notice(t('全作品の設定を保存しました。|Saved for all projects.'));
  });
  fill(saved);
  return {sync,current:()=>saved};
})();
