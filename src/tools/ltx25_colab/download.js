// Sequential result transfer. No whole-file Base64 RPC and no automatic retry loop.
(() => {
  const fault=(code,message)=>Object.assign(new Error(message),{code});
  function bounded(promise,ms,signal){
    return new Promise((resolve,reject)=>{
      const finish=(fn,value)=>{clearTimeout(timer);signal?.removeEventListener('abort',abort);fn(value);};
      const abort=()=>finish(reject,fault('CANCELLED','取得を中止しました / Transfer cancelled'));
      const timer=setTimeout(()=>finish(reject,fault('TIMEOUT','応答がありません。取得を停止しました / No response; transfer stopped')),ms);
      Promise.resolve(promise).then(v=>finish(resolve,v),e=>finish(reject,e));
      if(signal?.aborted)abort();else signal?.addEventListener('abort',abort,{once:true});
    });
  }
  const hex=bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
  function create(call,onProgress,{timeoutMs=30000,cleanupMs=3000,maxBytes=256*1024*1024}={}){
    let controller=null,blocked=false,state={phase:'idle',received:0,total:0};
    const update=extra=>{state={...state,...extra};onProgress(state);};
    return {
      get blocked(){return blocked;},get state(){return state;},cancel(){controller?.abort();},
      async recover(){await bounded(call('download_ping'),cleanupMs);blocked=false;update({phase:'recovered'});},
      async fetch(kind,resultId){
        if(controller||blocked)throw fault('BLOCKED','先に接続を確認してください / Check the connection first');
        if(!globalThis.crypto?.subtle)throw fault('CRYPTO','内容照合を利用できません。Driveから取得してください / Verification unavailable; download from Drive');
        controller=new AbortController();const signal=controller.signal,id=hex(crypto.getRandomValues(new Uint8Array(16)));
        const send=(action,values={})=>bounded(call(action,{id,...values}),timeoutMs,signal);
        update({phase:'starting',received:0,total:0,name:'',kind});
        let result=null,problem=null;
        try{
          const info=await send('download_begin',{kind,result_id:resultId});
          if(info.id!==id||info.chunk_bytes!==512*1024||!Number.isSafeInteger(info.bytes)||info.bytes<=0)throw fault('PROTOCOL','取得情報が不正です / Invalid transfer metadata');
          if(info.bytes>maxBytes)throw fault('SIZE','256MiBを超えるファイルはDriveから取得してください / Download files over 256 MiB from Drive');
          update({phase:'receiving',name:info.name,total:info.bytes});
          const parts=[];
          for(let offset=0;offset<info.bytes;){
            if(signal.aborted)throw fault('CANCELLED','取得を中止しました / Transfer cancelled');
            const chunk=await send('download_chunk',{offset});
            const expected=Math.min(info.chunk_bytes,info.bytes-offset);
            if(chunk.offset!==offset||chunk.next!==offset+expected||typeof chunk.base64!=='string'||chunk.base64.length>4*Math.ceil(info.chunk_bytes/3))throw fault('PROTOCOL','取得順序が一致しません / Transfer offset mismatch');
            const bytes=Uint8Array.from(atob(chunk.base64),c=>c.charCodeAt(0));
            if(bytes.length!==expected||hex(await bounded(crypto.subtle.digest('SHA-256',bytes),timeoutMs,signal))!==chunk.sha256)throw fault('CONTENT','取得内容が一致しません / Transfer content mismatch');
            parts.push(bytes);offset=chunk.next;update({received:offset});
          }
          if(signal.aborted)throw fault('CANCELLED','取得を中止しました / Transfer cancelled');
          result={...info,blob:new Blob(parts,{type:info.mime})};
        }catch(error){problem=error;if(error.code==='TIMEOUT')blocked=true;}
        finally{
          try{await bounded(call('download_close',{id}),cleanupMs);}catch{blocked=true;}
          if(signal.aborted&&!problem)problem=fault('CANCELLED','取得を中止しました / Transfer cancelled');
          controller=null;
          if(problem)update({phase:problem.code==='CANCELLED'?'cancelled':'error',error:problem.message});
          else update({phase:'complete'});
        }
        if(problem)throw problem;return result;
      }
    };
  }
  function describe(state,language){
    const en=language==='en';
    if(state.phase==='starting')return en?'Preparing transfer…':'取得を準備中…';
    if(state.phase==='receiving')return `${state.name}\n${(state.received/1e6).toFixed(1)} / ${(state.total/1e6).toFixed(1)} MB · ${Math.floor(100*state.received/(state.total||1))}%`;
    if(state.phase==='complete')return en?'Transfer complete · Content verified':'取得完了 · 内容の一致を確認しました';
    if(state.phase==='recovered')return en?'Connection confirmed. You can retry.':'接続を確認しました。再試行できます。';
    return state.error||'';
  }
  window.LTX25Download={create,describe};
})();
