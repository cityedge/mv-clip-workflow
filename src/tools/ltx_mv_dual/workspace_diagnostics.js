// Local-only support file. Keep it downloadable even if the Python kernel is
// no longer answering. Never dump the form, raw logs, RPC payloads or paths.
const diagnostics=(()=>{
  const pick=(o,keys)=>Object.fromEntries(keys.filter(k=>o?.[k]!=null).map(k=>[k,o[k]]));
  const cutId=id=>/^(?:C|KI)\d+$/i.test(id||'')?id:undefined;
  const events=[];
  let job=null,log='',logStatus,failure=[],last='',lastSample=null;
  function clear(){
    job=null;log=last='';logStatus=undefined;lastSample=null;failure=[];events.length=0;
  }
  // Keep only recognized technical fragments. A log line can contain a whole
  // prompt, a Drive path, credentials, or a signed URL, even on an error.
  function extract(raw){
    const messages=[];
    for(const line of String(raw||'').slice(-16000).replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g,'').split(/[\n\r]/)){
      const parts=line.match(/\b(?:[A-Za-z]{1,40}(?:Error|Exception)|Traceback|CUDA out of memory|out of memory|no face detected|file not found|invalid argument|no space left on device|connection reset|failed to allocate|allocation on device|permission denied|timed out|interrupted|cancelled|execution interrupted|got prompt|prompt executed in [\d.]+ seconds|model loaded|loaded (?:partially|completely)|requested to load|using ram pressure cache|device busy|CUDA error|unexpected EOF|runtime disconnected|Best Face ID|MSR|LTXV\w{1,35}|KSampler\w{0,18}|CLIPTextEncode|VAEDecode\w{0,18}|[0-9.]+ (?:GiB|MiB|GB|MB)|line \d{1,6})\b|(?:メモリ不足|顔を検出できません|素材不足|保存失敗|接続エラー|時間切れ|再実行|中止|未接続|前後込みで30秒まで)/gi);
      const frame=line.match(/File "[^"\n]*[\\/](execution|nodes|samplers|model_management|face_crop|ltx25_runtime|repair|workspace_media|mv_runtime|folder_paths|utils|ops|model_base)\.py", line (\d{1,6})/);
      if(frame)messages.push(frame[1]+'.py line '+frame[2]);
      else if(parts)messages.push(parts.slice(0,10).join(' · '));
    }
    return messages.slice(-80);
  }
  function error(msg){
    const hints=extract(msg);
    failure=hints.length?hints:['Unclassified error (free text omitted)'];
  }
  function start(action,v){
    if(!['mv_generate','repair'].includes(action))return;
    failure=[];log='';logStatus=undefined;last='';
    job={action,cut:cutId(selected),submitted:new Date().toISOString()};
    if(action==='repair'){
      Object.assign(job,pick(v,['engine','interval','confidence','strength','denoise','padding']),
        {portrait:!!v.portrait,source_take:source()?.take});
    }else{
      const ref=v.reference||{};
      Object.assign(job,pick(v,['mode','shape','fit','audio_mode','guide_memory','tiled','method','engine']),
        {engine_effective:activeEngine(),method_effective:activeMethod(),seed:Number(v.seed),
         start:Number(v.start),end:Number(v.end),seconds:v.audio_mode==='file'?v.end-v.start:Number(v.seconds),
         reference:pick(ref,['enabled','msr1','msr2','lora','guidance']),
         padding:v.padding,padding_default:v.padding_default});
    }
  }
  function captureLog(text,status){
    if(typeof text!=='string')return;
    logStatus=status;
    if(text)log=text;
  }
  function sample(s){
    lastSample=new Date().toISOString();
    captureLog(s.log_tail,s.log_status);
    if(s.error)error(s.error);
    const step=s.message?.match(/\d+\s*\/\s*\d+\s*$/)?.[0];
    const key=[s.operation,s.phase,step].join('/');
    if(last!==key){
      events.push({time:lastSample,cut:cutId(s.workspace_job?.cut),phase:s.phase,operation:s.operation,step,
        elapsed:s.elapsed,memory:pick(s.current_memory,['gpu_used_mib','ram_used_mib'])});
      if(events.length>96)events.shift();
      last=key;
    }
  }
  $('diagnostics').onclick=()=>{
    const now=new Date().toISOString(),b=batch||batchSummary,run=runInfo();
    const report={format:'mv-clip-diagnostics/1',version:'1.0.0-alpha.6',notebook:root.querySelector('.brand small').textContent,
      time:now,last_sample:lastSample,hardware:state.hardware,job,
      selection:{cut:cutId(selected),tab,issue:current()?.issue,mode:current()?.mode,
        engine:activeEngine(),method:activeMethod(),padding:padChoice(),padding_default:defaultPads},
      status:pick(state,['phase','operation','busy','elapsed','last_seed','repair_retry']),
      frames:state.frame_plan,performance:run.performance,
      batch:b?{total:b.items.length,saved:b.saved,cut:cutId(b.cut),cancel:b.cancel,drain:b.drain}:null,
      errors:failure,events,system_log_status:logStatus,system_log:extract(log||lastLog)};
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
    link.download='MV-Clip-'+report.notebook+'-diagnostics-'+now.replace(/[^\d]/g,'').slice(0,14)+'.json';
    root.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
    $('diagHint').textContent=t('診断JSONのダウンロードを開始しました。共有前に内容を確認してください。|Downloading diagnostic JSON. Review before sharing.');
  };
  return {start,sample,error,clear,captureLog};
})();
