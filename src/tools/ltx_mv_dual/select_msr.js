// Keep the ordinary pre-frame selector intact, including its inheritance choice.
function msrChoice(){
  const v=$('msrPre').value;
  return !v||v==='inherit'?null:Number(v);
}
function msrOverride(c){
  const live=!c||(hasScene()&&selected===c.id);
  const tag=live?activeEngine():resolve(c.engine_choice,defaultEngine);
  const enabled=live?hasScene()&&$('refEnabled').checked:c.reference_enabled;
  if(!enabled||tag!=='LTX25')return null;
  return (live?msrChoice():c.msr_pre)??policy.current().msr_pre;
}
function msrLabel(){
  const pre=msrOverride(),active=pre!=null;
  $('msrPre').parentNode.hidden=activeEngine()!=='LTX25';
  $('preChoice').hidden=active;
  $('msrApplied').hidden=!active;
  if(active)$('msrApplied').textContent='MSR '+pre+'F';
}
function refreshPaddingIssues(){
  for(const c of cuts)if(!c.issue||c.issue==='padding'){
    c.issue=framePlan(c.run_seconds??c.seconds,c.padding,c).total>720?'padding':'';
  }
  drawCuts();drawQueue();
}
