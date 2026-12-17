const policy=(()=>{
  let saved=session11.settings.current, warning=session11.settings.warning;
  const defaults=session11.settings.defaults, section=$('advanced');
  const button=root.querySelector('[data-tab="advanced"]');
  $('runtimeRestart').hidden=!session11.manualRestart;
  const read=()=>({flf_restart:$('flfRestart').value==='yes',guide_reserve:$('guideReserve').value,
    restart_after:$('restartAfter').valueAsNumber,mp3_pcm:$('mp3Pcm').value==='yes'});
  const dirty=()=>{
    const draft=read();
    return Object.keys(defaults).some(k=>draft[k]!==saved[k]);
  };
  function fill(data){
    $('flfRestart').value=data.flf_restart?'yes':'no';
    $('guideReserve').value=data.guide_reserve;
    $('restartAfter').value=data.restart_after;
    $('mp3Pcm').value=data.mp3_pcm?'yes':'no';
  }
  function sync(){
    const changed=dirty(),busy=occupied()||!!batch;
    const valid=validNumber($('restartAfter'));
    button.classList.toggle('warn',changed||warning);
    $('policyStatus').textContent=!valid?t('1〜30の整数を指定|Enter 1–30 whole seconds'):
      changed?t('未適用|Not applied'):warning?t('初期値を使用|Using defaults'):t('適用中|Active');
    $('policyStatus').classList.toggle('warn',changed||warning);
    $('policyWarning').hidden=!warning;
    for(const el of section.querySelectorAll('select,input,button'))el.disabled=busy;
    $('policyRestart').disabled=busy||state.restart_allowed===false;
    $('policySave').disabled=busy||!valid||(!changed&&!warning);
  }
  section.oninput=section.onchange=sync;
  $('policyDefault').onclick=()=>{fill(defaults);sync();};
  $('policySave').onclick=()=>exclusive(async()=>{
    const info=await call('runtime_options',{save:read()});
    saved=info.current;warning=info.warning;fill(saved);
    notice(t('全作品の設定を保存しました。|Saved for all projects.'));
  });
  fill(saved);
  return {sync,current:()=>saved};
})();
