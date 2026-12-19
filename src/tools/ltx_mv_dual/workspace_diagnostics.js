// Local-only support file. Keep it downloadable even if the Python kernel is
// no longer answering. Never dump the form, raw logs, RPC payloads or paths.
const diagnostics=(()=>{
  const pick=(o,keys)=>Object.fromEntries(keys.filter(k=>o?.[k]!=null).map(k=>[k,o[k]]));
  const cutId=id=>/^(?:C|KI)\d+$/i.test(id||'')?id:undefined;
  const events=[];
  // A status poll and the on-demand report often contain the same log tail.
  // Keep the full PyTorch timestamp: several recoveries can occur within 1 ms.
  let recovered=new Map();
  function collectWarnings(map,rows){
    for(const row of rows||[]){
      if(!/^\d{4} \d\d:\d\d:\d\d\.\d{1,9}$/.test(row.time))continue;
      if(map.has(row.time)&&!row.phase)continue;
      map.set(row.time,{time:row.time,cut:cutId(row.cut)??null,
        operation:['generate','repair'].includes(row.operation)?row.operation:null,
        phase:/^[a-z0-9_]{1,30}$/.test(row.phase||'')?row.phase:null});
      if(map.size>256)map.delete(map.keys().next().value);
    }
  }
  let job=null,log='',logStatus,failure=[],last='',lastSample=null,lastMemory=null,logTime=null;
  function clear(){
    recovered=new Map();
    job=null;log=last='';logStatus=undefined;lastSample=lastMemory=logTime=null;failure=[];events.length=0;
  }
  // Keep only recognized technical fragments. A log line can contain a whole
  // prompt, a Drive path, credentials, or a signed URL, even on an error.
  function extract(raw){
    const messages=[];
    for(const line of String(raw||'').slice(-16000).replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g,'').split(/[\n\r]/)){
      const parts=line.match(/\b(?:[A-Za-z]{1,40}(?:Error|Exception)|Traceback|CUDA out of memory|out of memory|no face detected|file not found|invalid argument|no space left on device|connection reset|failed to allocate|allocation on device|permission denied|timed out|interrupted|cancelled|execution interrupted|got prompt|prompt executed in [\d.]+ seconds|model loaded|loaded (?:partially|completely)|requested to load|using ram pressure cache|device busy|CUDA error|unexpected EOF|runtime disconnected|Best Face ID|MSR|LTXV\w{1,35}|KSampler\w{0,18}|CLIPTextEncode|VAEDecode\w{0,18}|[0-9.]+ (?:GiB|MiB|GB|MB)|line \d{1,6})\b|(?:メモリ不足|顔を検出できません|素材不足|保存失敗|接続エラー|時間切れ|再実行|中止|未接続|前後込みで30秒まで)/gi);
      const reason=line.match(/\b(?:connection to remote host was lost|connection refused|connection closed|engine stopped|run setup cell ① first|failed to fetch|device-side assert triggered|expected all tensors to be on the same device|cuda:\d+|(?:CUDA|CPU)(?:Half|BFloat16|Float)?Tensor|bfloat16|float16|errno \d{1,4}|videoVAE|LTX25|LTX23|LTX MSR|guide complete|unloaded partially|fully loaded|offloaded|freed|\d{1,5}\/\d{1,5}(?= \[))\b/gi);
      const frame=line.match(/File "[^"\n]*[\\/](execution|nodes|samplers|model_management|face_crop|ltx25_runtime|repair|workspace_media|mv_runtime|folder_paths|utils|ops|model_base)\.py", line (\d{1,6})/);
      if(frame)messages.push(frame[1]+'.py line '+frame[2]);
      else if(parts||reason)messages.push([...(parts||[]),...(reason||[])].slice(0,12).join(' · '));
    }
    return messages.slice(-80);
  }
  function error(msg){
    const hints=extract(msg);
    failure=hints.length?hints:['Unclassified error (free text omitted)'];
  }
  function start(action,v){
    if(!['mv_generate','repair','upscale','split_vocals','preview','restart'].includes(action))return;
    failure=[];log='';logStatus=undefined;logTime=null;last='';
    job={action,submitted:new Date().toISOString()};
    if(action==='split_vocals'||action==='restart')return;
    if(action==='upscale'){
      Object.assign(job,pick(v,['quality','scope','force']),{cut:cutId(v.name?.split('_')[0])});
      return;
    }
    job.cut=cutId(v.mv_context?.cut_id||v.cut||selected);
    if(action==='repair'){
      Object.assign(job,pick(v,['engine','interval','confidence','strength','denoise','padding']),
        {portrait:!!v.portrait,source_take:source()?.take});
    }else{
      const ref=v.reference||{};
      Object.assign(job,pick(v,['mode','shape','fit','audio_mode','guide_memory','tiled','method','engine']),
        {engine_effective:activeEngine(),method_effective:activeMethod(),seed:Number(v.seed),
         voice:v.voice,voice_default:v.voice_default,
         start:Number(v.start),end:Number(v.end),seconds:v.audio_mode==='file'?v.end-v.start:Number(v.seconds),
         reference:pick(ref,['enabled','msr1','msr2','lora','guidance']),
         padding:v.padding,padding_default:v.padding_default});
    }
  }
  function captureLog(text,status,rows){
    collectWarnings(recovered,rows);
    if(typeof text!=='string')return;
    logStatus=status;
    if(text){log=text;logTime=new Date().toISOString();}
  }
  function sample(s){
    lastSample=new Date().toISOString();
    if(s.current_memory)lastMemory={...pick(s.current_memory,['gpu_used_mib','ram_used_mib']),time:lastSample};
    captureLog(s.log_tail,s.log_status,s.cuda_recoveries);
    if(s.error)error(s.error);
    const step=s.message?.match(/\d+\s*\/\s*\d+\s*$/)?.[0];
    const checks=['generate','repair'].includes(s.operation)?s.history_retries_used:undefined;
    const key=[s.operation,s.phase,step,checks,s.backend?.pid,s.backend?.exit_code,s.backend?.oom_kill].join('/');
    if(last!==key){
      events.push({time:lastSample,cut:cutId(s.workspace_job?.cut),phase:s.phase,operation:s.operation,step,
        elapsed:s.elapsed,history_retries_used:checks,memory:pick(s.current_memory,['gpu_used_mib','ram_used_mib']),
        backend:s.backend&&pick(s.backend,['pid','exit_code','oom_kill'])});
      if(events.length>96)events.shift();
      last=key;
    }
  }
  function backend(v){
    return v&&{...pick(v,['pid','exit_code','stopped','oom_kill_start','oom_kill']),
      last_exit:v.last_exit&&pick(v.last_exit,['pid','exit_code','oom_kill','time'])};
  }
  function snapshot(){
    const now=new Date().toISOString(),b=batch||batchSummary,run=runInfo();
    const platform=typeof session11==='undefined'||session11.managedBackend?'Colab':'Windows';
    const w=state.workspace_job,active=['generate','repair'].includes(state.operation);
    const cut=active?cutId(w?.cut):state.operation==='upscale'?cutId(state.upscale_cut):undefined;
    return {format:'mv-clip-diagnostics/1',version:'1.0.0-alpha.6',notebook:root.querySelector('.brand small').textContent,
      platform,time:now,summary:[],last_sample:lastSample,
      hardware:pick(state.hardware,['gpu','vram_gib','ram_gib','torch','comfy_pin','version']),job,
      capture:{source:'browser_cache',connection:'unknown',memory:lastMemory},
      selection:{cut:cutId(selected),tab,issue:current()?.issue,mode:current()?.mode,
        engine:activeEngine(),method:activeMethod(),padding:padChoice(),padding_default:defaultPads},
      status:{...pick(state,['phase','operation','busy','elapsed','last_seed','repair_retry']),
        ...(state.operation==='upscale'?pick(state,['upscale_done','upscale_take','upscale_total','upscale_quality']):{}),
        cut,submitting,...(active?pick(w,['mode','engine','method']):{}),
        history_retries_used:active?state.history_retries_used:undefined},
      backend:backend(state.backend),frames:state.frame_plan,performance:active?run.performance:state.performance,
      batch:b?{active:!!batch,repeat:b.repeat,total:b.items.length,saved:b.saved,cut:cutId(b.cut),cancel:b.cancel,drain:b.drain}:null,
      errors:failure,events:events.slice(),system_log_status:logStatus,system_log_time:logTime,system_log:extract(log||lastLog)};
  }
  async function refresh(report,warnings){
    let timer;
    try{
      const s=await Promise.race([call('error_report'),new Promise(resolve=>{timer=setTimeout(resolve,3000);})]);
      if(!s?.measured_ms)return;
      collectWarnings(warnings,s.cuda_recoveries);
      const time=new Date(s.measured_ms).toISOString();
      report.capture={source:'generator',time,connection:s.connection,cut:cutId(s.cut),
        ...pick(s,['operation','phase','busy','step','mode','engine','method','completed','total','quality','take']),
        memory:s.memory?{...pick(s.memory,['gpu_used_mib','ram_used_mib']),time}:report.capture.memory};
      if(s.backend?.pid!=null)report.backend=backend(s.backend);
      const extra=extract(s.error);
      if(extra.length)report.errors=[...new Set([...report.errors,...extra])];
      report.system_log_status=s.log_status;
      const lines=extract(s.log_tail);
      if(lines.length){report.system_log=lines;report.system_log_time=time;}
    }catch{
      // The Python kernel may already be unreachable. The button must still work.
    }finally{clearTimeout(timer);}
  }
  function describe(r,warnings){
    r.warnings={cudaMallocAsync:{recovered:warnings.size>0,count:warnings.size,
      events:[...warnings.values()]}};
    const c=r.capture,s=r.status,j=r.job||{},m=c.memory,p=r.backend;
    const mem=v=>Number.isFinite(v)?(v/1024).toFixed(2)+' GiB':'—';
    const connection=({responding:'応答あり|Responding',unreachable:'応答なし|No response',
      offline:'未接続|Offline',exited:'プロセス終了|Process exited'})[c.connection]||'未確認|Unknown';
    const lines=[
      c.source==='generator'?t('保存時に取得|Snapshot at export'):t('Generatorから応答なし。画面の最終記録を使用|Generator unreachable. Using last browser sample'),
      j.action&&[t('依頼|Requested'),j.cut,j.action,j.mode,j.engine_effective||j.engine,j.method_effective,j.quality].filter(Boolean).join(' · '),
      [t('実行状況|Status'),c.cut||s.cut,c.operation||s.operation,c.phase||s.phase,c.step,c.mode||s.mode,
        c.engine||s.engine,c.method||s.method].filter(Boolean).join(' · '),
      r.batch&&[(r.batch.repeat?t('テイク保存済み |Takes saved '):t('バッチ保存済み |Batch saved '))+r.batch.saved+'/'+r.batch.total,r.batch.cut].filter(Boolean).join(' · '),
      'ComfyUI · '+t(connection)+(p?.pid?' · PID '+p.pid:'')+(p?.exit_code!=null?' · Exit '+p.exit_code:''),
      'RAM '+mem(m?.ram_used_mib)+' · GPU '+mem(m?.gpu_used_mib)+(m?.time?' · '+m.time:''),
      warnings.size?t('回復済みの警告 · cudaMallocAsync |Recovered warnings · cudaMallocAsync ')+
        warnings.size+t('件（直近最大256件）| (up to 256 recent events)'):null,
      r.errors.slice(-3).join(' / ')];
    r.summary=lines.filter(Boolean);
  }
  $('diagnostics').onclick=async()=>{
    const button=$('diagnostics'),hint=$('diagHint');
    if(button.disabled)return;
    button.disabled=true;
    hint.textContent=t('状態を確認中…|Checking current status…');
    try{
      // Freeze the click-time cut and event history before the next batch item starts.
      const report=snapshot(),cache=recovered,warnings=new Map(cache);
      if(typeof session11!=='undefined')await refresh(report,warnings);
      collectWarnings(cache,warnings.values());
      describe(report,warnings);
      download(report);
      hint.textContent=report.capture.source==='generator'
        ?t('報告用JSONの保存を開始しました。共有前に内容を確認してください。|Saving JSON. Review before sharing.')
        :t('応答がないため画面の最終記録を保存します。共有前に確認してください。|No response. Saving cached data. Review before sharing.');
    }catch{
      hint.textContent=t('保存できませんでした。画面を閉じずに再度お試しください。|Could not save. Keep the form open and try again.');
    }finally{button.disabled=false;}
  };
  function download(report){
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
    link.download='MV-Clip-'+report.notebook+'-error-report-'+report.time.replace(/[^\d]/g,'').slice(0,14)+'.json';
    root.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  }
  return {start,sample,error,clear,captureLog};
})();
